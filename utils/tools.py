# Find the tools array and add the read_file tool definition
# It should be added after the create_file_and_add_code tool

tools = [
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Execute a shell command in the sandbox. IMPORTANT: Always use absolute paths (e.g., /root/tmp/my-project/...) instead of cd commands. The environment resets between commands, so combine related commands with && or ;. Create directories with 'mkdir -p' before using them.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {
                        "type": "string",
                        "description": "The service ID of the sandbox"
                    },
                    "command": {
                        "type": "string",
                        "description": "The shell command to execute. Use absolute paths like /root/tmp/my-project instead of relative paths."
                    }
                },
                "required": ["service_id", "command"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_file_and_add_code",
            "description": "Create or overwrite a file with the provided code content. Automatically creates parent directories if needed. Use absolute paths like /root/tmp/my-project/src/App.jsx",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {
                        "type": "string",
                        "description": "The service ID of the sandbox"
                    },
                    "file_path": {
                        "type": "string",
                        "description": "Absolute path to the file (e.g., /root/tmp/my-project/src/App.jsx)"
                    },
                    "code": {
                        "type": "string",
                        "description": "The complete code content to write to the file"
                    }
                },
                "required": ["service_id", "file_path", "code"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a file in the sandbox. Use this before modifying files to understand their current content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {
                        "type": "string",
                        "description": "The service ID of the sandbox"
                    },
                    "file_path": {
                        "type": "string",
                        "description": "Absolute path to the file (e.g., /root/tmp/my-project/src/App.jsx)"
                    }
                },
                "required": ["service_id", "file_path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "start_app",
            "description": "Start the React application on port 80 and expose it externally. Run this ONLY ONCE after all files are created.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {
                        "type": "string",
                        "description": "The service ID of the sandbox"
                    }
                },
                "required": ["service_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "expose_endpoint",
            "description": "Expose a port on the sandbox to make it accessible from the internet. Required before starting web servers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {
                        "type": "string",
                        "description": "The service ID of the sandbox"
                    },
                    "port": {
                        "type": "integer",
                        "description": "The port number to expose (usually 80 for web apps)"
                    }
                },
                "required": ["service_id", "port"]
            }
        }
    }
]