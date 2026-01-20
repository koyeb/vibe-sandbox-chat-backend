import os
from koyeb import Sandbox
from start_app import set_up_environment

def create_sandbox_client(image: str = "ubuntu", name: str = "example-sandbox"):
    api_token = os.getenv("KOYEB_API_TOKEN")
    print(api_token)
    if not api_token:
        print("Error: KOYEB_API_TOKEN not set")
        return

    sandbox = None
    try:
        sandbox = Sandbox.create(
            image=image,
            name=name,
            wait_ready=True,
            api_token=api_token,
            instance_type="small"
        )

        # Check status
        is_healthy = sandbox.is_healthy()
        print(f"Healthy: {is_healthy}")
        print(f"Sandbox ID: {sandbox.service_id}")

        # Set up environment inside the sandbox
        setup_result = set_up_environment(sandbox.service_id)
        print(setup_result)
        
        # Start the app and expose the endpoint
        from start_app import start_app
        start_result = start_app(sandbox.service_id)
        print(start_result)

        return sandbox.service_id

    except Exception as e:
        print(f"Error: {e}")