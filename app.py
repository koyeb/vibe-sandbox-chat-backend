import asyncio
from typing import Optional, List, AsyncGenerator
from pydantic import BaseModel
from huggingface_hub import InferenceClient
import json

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import os
from utils.tools import tools

# Import model configuration
from model_config import AVAILABLE_MODELS, MODEL_ROUTING

# Fix the import - make sure this function exists and is properly imported
try:
    from get_sandbox_url import get_sandbox_url
except ImportError as e:
    print(f"Warning: Could not import get_sandbox_url: {e}")
    def get_sandbox_url(service_id: str) -> str:
        """Fallback function if import fails"""
        return f"https://sandbox-{service_id}.koyeb.app"

from sandbox_agent import process_chat_with_tools_streaming
from create_sandbox import create_sandbox_client
from delete_sandbox import delete_sandbox
from utils.websocket_utils import add_log_connection, remove_log_connection, log_connections, process_queued_logs, get_queue_size

app = FastAPI()
HF_TOKEN = os.getenv("HF_TOKEN")
print(f"Using HF_TOKEN: {HF_TOKEN}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows all origins
    allow_credentials=True,
    allow_methods=["*"],  # Allows all methods
    allow_headers=["*"],  # Allows all headers
)

class Message(BaseModel):
    role: str  # "user", "assistant", or "system"
    content: str

class ChatRequest(BaseModel):
    model: str = "Qwen/Qwen2.5-7B-Instruct"
    messages: List[Message]
    serviceId: Optional[str] = None

class CreateSandboxRequest(BaseModel):
    image: str = "koyeb/sandbox"
    name: str = "example-sandbox"

class DeleteRequest(BaseModel):
    serviceId: str

@app.get("/")
def read_root():
    return {"Hello": "World"}

# Helper function to create InferenceClient based on model routing
def create_inference_client(model: str) -> tuple[InferenceClient, Optional[str]]:
    """
    Create an InferenceClient for the given model.
    Returns (client, endpoint_url) where endpoint_url is None for local models.
    """
    if model in MODEL_ROUTING:
        # External endpoint
        endpoint_config = MODEL_ROUTING[model]
        client = InferenceClient(model=endpoint_config["endpoint"], token=HF_TOKEN)
        return client, endpoint_config["endpoint"]
    else:
        # Local HF model
        client = InferenceClient(model, token=HF_TOKEN)
        return client, None

@app.post("/sandbox")
async def create_sandbox(request: CreateSandboxRequest):
    """Create a new sandbox and return the service ID"""
    try:
        print(f"Creating sandbox with image: {request.image}, name: {request.name}")
        service_id = create_sandbox_client(image=request.image, name=request.name)
        
        if not service_id:
            return {
                "success": False,
                "error": "Failed to create sandbox - no service ID returned"
            }
        
        return {
            "success": True,
            "serviceId": service_id,
            "message": f"Sandbox created successfully"
        }
    except Exception as e:
        print(f"Error creating sandbox: {e}")
        import traceback
        traceback.print_exc()
        return {
            "success": False,
            "error": str(e)
        }

@app.websocket("/ws/chat/{serviceId}")
async def websocket_chat_endpoint(websocket: WebSocket, serviceId: str):
    """WebSocket endpoint for streaming chat with tool execution"""
    await websocket.accept()
    print(f"[WebSocket Chat] New connection for sandbox: {serviceId}")
    
    try:
        # Send connection confirmation
        await websocket.send_json({
            "type": "connection",
            "message": f"Connected to sandbox {serviceId}",
            "serviceId": serviceId
        })
        
        # Listen for messages
        while True:
            # Receive message from client
            data = await websocket.receive_json()
            
            print(f"[WebSocket Chat] Received message: {data}")
            
            # Extract chat parameters
            model = data.get("model", "Qwen/Qwen2.5-7B-Instruct")
            messages = data.get("messages", [])
            max_iterations = data.get("max_iterations", 10)
            
            # Create inference client
            client, endpoint_url = create_inference_client(model)
            
            if endpoint_url:
                print(f"Using external endpoint for {model}: {endpoint_url}")
            else:
                print(f"Using local HF Inference API for {model}")
            
            # Convert messages to dict format
            messages_dict = [
                {"role": msg["role"], "content": msg["content"]} 
                for msg in messages
            ]
            
            # Skip processing if no messages
            if not messages_dict:
                print(f"[WebSocket Chat] No messages to process, skipping")
                await websocket.send_json({
                    "type": "error",
                    "error": "No messages provided",
                    "message": "Please provide at least one message"
                })
                continue
            
            # Stream the agent's work
            try:
                async for chunk in process_chat_with_tools_streaming(
                    client=client,
                    messages_dict=messages_dict,
                    tools=tools,
                    service_id=serviceId,
                    max_iterations=max_iterations,
                    log_service_id=serviceId,
                    model=model
                ):
                    # Send each chunk to the client
                    await websocket.send_json(chunk)
                
                # Send completion message
                await websocket.send_json({
                    "type": "done",
                    "message": "Agent workflow completed",
                    "serviceId": serviceId
                })
                
            except Exception as e:
                print(f"[WebSocket Chat] Error during processing: {e}")
                import traceback
                traceback.print_exc()
                
                await websocket.send_json({
                    "type": "error",
                    "error": str(e),
                    "message": f"Error processing chat: {str(e)}"
                })
    
    except WebSocketDisconnect:
        print(f"[WebSocket Chat] Client disconnected from sandbox {serviceId}")
    except Exception as e:
        print(f"[WebSocket Chat] Error: {e}")
        import traceback
        traceback.print_exc()
        try:
            await websocket.send_json({
                "type": "error",
                "error": str(e)
            })
        except:
            pass
    finally:
        try:
            if websocket.client_state.name != "DISCONNECTED":
                await websocket.close()
                print(f"[WebSocket Chat] Closed connection for {serviceId}")
        except Exception as e:
            print(f"[WebSocket Chat] Error closing connection: {e}")

@app.get("/file-structure")
def get_file_structure(serviceId: str):
    from run_command import run_command
    
    # Exclude node cache and show actual project files with spaces between entries
    command = "find /tmp -type f -o -type d | grep -v node-compile-cache | head -50 | tr '\\n' ' '"
    output = run_command(serviceId, command)
    return {"file_structure": output}

@app.post("/delete-sandbox")
def delete_sandbox_request(request: DeleteRequest):
    delete_sandbox(request.serviceId)
    return {"message": f"Sandbox with ID {request.serviceId} has been deleted."}

# Websocket endpoint that updates the client when any logs are generated on the server side
@app.websocket("/ws/logs/{serviceId}")
async def websocket_logs_endpoint(websocket: WebSocket, serviceId: str):
    print(f"New WebSocket log connection for serviceId: {serviceId}")
    """Dedicated endpoint for streaming tool execution logs"""
    
    await websocket.accept()
    
    # Add this connection using the utility function
    add_log_connection(serviceId, websocket)
    
    # Local heartbeat counter for this connection
    heartbeat_counter = 0
    
    try:
        await websocket.send_json({
            "type": "connection_status",
            "message": f"📡 Connected to sandbox {serviceId} logs"
        })
        
        # Keep connection alive and process queued logs
        while True:
            # Process any queued logs from sync contexts
            await process_queued_logs()
            
            await asyncio.sleep(1)  # Check for logs every second
            
            # Increment heartbeat counter
            heartbeat_counter += 1
                
            # Send heartbeat every 30 iterations (30 seconds)
            if heartbeat_counter >= 30:
                try:
                    await websocket.send_json({
                        "type": "heartbeat", 
                        "message": "💓 Connection alive"
                    })
                    heartbeat_counter = 0  # Reset counter
                except Exception as e:
                    print(f"Heartbeat failed for {serviceId}: {e}")
                    break  # Exit loop if heartbeat fails
            
    except Exception as e:
        print(f"WebSocket log connection error for {serviceId}: {e}")
        # Don't try to send error message - connection is likely dead
    finally:
        # Remove connection first
        remove_log_connection(serviceId, websocket)
        
        # Only try to close if not already closed
        try:
            # Check if websocket is still open before closing
            if websocket.client_state.name != "DISCONNECTED":
                await websocket.close()
                print(f"[WebSocket] Closed connection for {serviceId}")
            else:
                print(f"[WebSocket] Connection already closed for {serviceId}")
        except RuntimeError as e:
            # Connection already closed, ignore
            print(f"[WebSocket] Connection already closed during cleanup for {serviceId}: {e}")
        except Exception as e:
            print(f"[WebSocket] Error closing connection for {serviceId}: {e}")

@app.get("/url/{serviceId}")
def get_service_url(serviceId: str):
    """Get the URL for a specific service"""
    try:
        url = get_sandbox_url(serviceId)
        return {"url": url}
    except Exception as e:
        print(f"Error getting sandbox URL for {serviceId}: {e}")
        return {
            "url": None,
            "error": f"Could not retrieve URL for service {serviceId}: {str(e)}"
        }

@app.get("/debug/queue-status")
def get_queue_status():
    """Debug endpoint to check log queue status"""
    return {
        "queue_size": get_queue_size(),
        "active_connections": {
            service_id: len(connections) 
            for service_id, connections in log_connections.items()
        }
    }

@app.get("/models")
def get_models():
    """Get available models with routing information"""
    return {
        "models": AVAILABLE_MODELS,
        "routing": {
            "local": [model for model in AVAILABLE_MODELS.keys() if model not in MODEL_ROUTING],
            "external": {
                model: config["endpoint"] 
                for model, config in MODEL_ROUTING.items()
            }
        }
    }


