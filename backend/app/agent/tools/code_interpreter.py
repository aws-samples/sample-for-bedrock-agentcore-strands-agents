"""
Code Interpreter Tool for Zmead AI Agent.
Supports AgentCore Code Interpreter or local execution fallback.
"""

import logging
import subprocess
import tempfile
import os
import glob
import boto3
from typing import Literal, Dict, Any, Optional, List
from strands import tool

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class CodeInterpreterTool:
    """
    Tool for executing code.
    
    Supports Python, JavaScript, and Shell execution.
    Uses AgentCore Code Interpreter when available, falls back to local execution.
    """
    
    def __init__(
        self,
        region: str = "us-west-2",
        timeout_seconds: int = 300,  # 5 minutes default for local
        use_agentcore: bool = False,  # Disabled by default for local dev
        user_id: str = "",
        conversation_id: str = "",
    ):
        """
        Initialize the Code Interpreter tool.
        
        Args:
            region: AWS region for AgentCore services
            timeout_seconds: Maximum execution timeout
            use_agentcore: Whether to use AgentCore (requires AWS setup)
            user_id: User ID for S3 file storage
            conversation_id: Conversation ID for S3 file storage
        """
        self.region = region
        self.timeout_seconds = timeout_seconds
        self.use_agentcore = use_agentcore
        self.user_id = user_id
        self.conversation_id = conversation_id
        self._interpreter = None
        self._session_started = False
        self._s3_client = None
    
    @property
    def s3_client(self):
        """Lazy initialization of S3 client."""
        if self._s3_client is None:
            self._s3_client = boto3.client("s3", region_name=settings.s3_region)
        return self._s3_client
    
    def _get_agentcore_interpreter(self):
        """Try to get AgentCore interpreter."""
        if self._interpreter is None:
            try:
                from strands_tools.code_interpreter import AgentCoreCodeInterpreter
                self._interpreter = AgentCoreCodeInterpreter(region=self.region)
            except ImportError:
                try:
                    from bedrock_agentcore.tools.code_interpreter_client import CodeInterpreter
                    self._interpreter = CodeInterpreter(self.region)
                except ImportError:
                    return None
        return self._interpreter
    
    def _execute_local_python(self, code: str, timeout: int) -> Dict[str, Any]:
        """Execute Python code locally."""
        # Track files in /tmp before execution
        tmp_dir = tempfile.gettempdir()
        files_before = set(glob.glob(os.path.join(tmp_dir, '*')))
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write(code)
            f.flush()
            temp_file = f.name
        
        try:
            result = subprocess.run(  # nosemgrep: dangerous-subprocess-use-audit — agent code execution tool, input is LLM-generated code
                ['python3', temp_file],
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=tmp_dir,
            )
            
            output = result.stdout
            if result.stderr:
                output += f"\n[stderr]\n{result.stderr}"
            
            # Check for new files created in /tmp
            files_after = set(glob.glob(os.path.join(tmp_dir, '*')))
            new_files = files_after - files_before - {temp_file}
            
            # Upload new files to S3
            uploaded_files = self._upload_files_to_s3(new_files)
            
            return {
                "status": "success" if result.returncode == 0 else "error",
                "output": output.strip(),
                "return_code": result.returncode,
                "files": uploaded_files,
            }
        except subprocess.TimeoutExpired:
            return {
                "status": "error",
                "output": f"Execution timed out after {timeout} seconds",
            }
        except Exception as e:
            return {
                "status": "error",
                "output": str(e),
            }
        finally:
            if os.path.exists(temp_file):
                os.unlink(temp_file)
    
    def _execute_local_javascript(self, code: str, timeout: int) -> Dict[str, Any]:
        """Execute JavaScript code locally using Node.js."""
        # Track files in /tmp before execution
        tmp_dir = tempfile.gettempdir()
        files_before = set(glob.glob(os.path.join(tmp_dir, '*')))
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.js', delete=False) as f:
            f.write(code)
            f.flush()
            temp_file = f.name
        
        try:
            result = subprocess.run(
                ['node', temp_file],
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=tmp_dir,
            )
            
            output = result.stdout
            if result.stderr:
                output += f"\n[stderr]\n{result.stderr}"
            
            # Check for new files created in /tmp
            files_after = set(glob.glob(os.path.join(tmp_dir, '*')))
            new_files = files_after - files_before - {temp_file}
            
            # Upload new files to S3
            uploaded_files = self._upload_files_to_s3(new_files)
            
            return {
                "status": "success" if result.returncode == 0 else "error",
                "output": output.strip(),
                "return_code": result.returncode,
                "files": uploaded_files,
            }
        except subprocess.TimeoutExpired:
            return {
                "status": "error",
                "output": f"Execution timed out after {timeout} seconds",
            }
        except FileNotFoundError:
            return {
                "status": "error",
                "output": "Node.js is not installed. Please install Node.js to run JavaScript code.",
            }
        except Exception as e:
            return {
                "status": "error",
                "output": str(e),
            }
        finally:
            if os.path.exists(temp_file):
                os.unlink(temp_file)
    
    def _upload_files_to_s3(self, file_paths: set) -> List[Dict[str, Any]]:
        """Upload files to S3 and return file info with URLs."""
        uploaded_files = []
        
        if not self.user_id or not self.conversation_id:
            logger.warning("No user_id or conversation_id set, skipping S3 upload")
            return uploaded_files
        
        bucket_name = settings.s3_bucket_name
        if not bucket_name:
            logger.warning("No S3 bucket configured, skipping upload")
            return uploaded_files
        
        for file_path in file_paths:
            try:
                if not os.path.isfile(file_path):
                    continue
                
                filename = os.path.basename(file_path)
                
                # Skip temporary/system files
                if filename.startswith('.') or filename.endswith('.pyc'):
                    continue
                
                # Determine content type
                content_type = self._get_content_type(filename)
                
                # Generate S3 key
                s3_key = f"{self.user_id}/{self.conversation_id}/outputs/{filename}"
                
                # Upload to S3
                with open(file_path, 'rb') as f:
                    self.s3_client.put_object(
                        Bucket=bucket_name,
                        Key=s3_key,
                        Body=f.read(),
                        ContentType=content_type,
                    )
                
                # Generate URL
                file_url = f"https://{bucket_name}.s3.{settings.s3_region}.amazonaws.com/{s3_key}"
                file_size = os.path.getsize(file_path)
                
                uploaded_files.append({
                    "name": filename,
                    "url": file_url,
                    "size": file_size,
                    "content_type": content_type,
                })
                
                logger.info(f"Uploaded file to S3: {filename} -> {s3_key}")
                
            except Exception as e:
                logger.error(f"Failed to upload file {file_path}: {e}")
        
        return uploaded_files
    
    def _get_content_type(self, filename: str) -> str:
        """Get content type from filename."""
        ext = filename.lower().split('.')[-1] if '.' in filename else ''
        content_types = {
            'txt': 'text/plain',
            'md': 'text/markdown',
            'html': 'text/html',
            'css': 'text/css',
            'js': 'application/javascript',
            'json': 'application/json',
            'xml': 'application/xml',
            'csv': 'text/csv',
            'pdf': 'application/pdf',
            'png': 'image/png',
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'gif': 'image/gif',
            'svg': 'image/svg+xml',
            'mp4': 'video/mp4',
            'mp3': 'audio/mpeg',
            'zip': 'application/zip',
            'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        }
        return content_types.get(ext, 'application/octet-stream')
    
    def _execute_local_shell(self, code: str, timeout: int) -> Dict[str, Any]:
        """Execute shell commands locally."""
        try:
            result = subprocess.run(  # nosemgrep: dangerous-subprocess-use-audit — agent shell execution tool, input is LLM-generated code
                ['/bin/sh', '-c', code],
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=tempfile.gettempdir(),
            )
            
            output = result.stdout
            if result.stderr:
                output += f"\n[stderr]\n{result.stderr}"
            
            return {
                "status": "success" if result.returncode == 0 else "error",
                "output": output.strip(),
                "return_code": result.returncode,
            }
        except subprocess.TimeoutExpired:
            return {
                "status": "error",
                "output": f"Execution timed out after {timeout} seconds",
            }
        except Exception as e:
            return {
                "status": "error",
                "output": str(e),
            }
    
    @tool
    def execute_code(
        self,
        language: Literal["python", "javascript", "shell"],
        code: str,
        timeout_seconds: Optional[int] = None,
    ) -> str:
        """
        Execute code in a sandboxed environment.
        
        Use this tool to run Python, JavaScript, or Shell code.
        The code can perform calculations, analyze data, generate files, etc.
        
        Args:
            language: Programming language - "python", "javascript", or "shell"
            code: The code to execute
            timeout_seconds: Optional timeout override (default 300 seconds)
        
        Returns:
            A string containing the execution output or error message.
        """
        timeout = min(timeout_seconds or self.timeout_seconds, 3600)
        
        # Try AgentCore first if enabled
        if self.use_agentcore:
            interpreter = self._get_agentcore_interpreter()
            if interpreter:
                try:
                    result = self._execute_with_agentcore(interpreter, language, code, timeout)
                    return self._format_result(result, language)
                except Exception as e:
                    logger.error(f"AgentCore execution failed: {e}")
                    return f"Error: Code execution service unavailable. Please try again later."
            else:
                return "Error: Code execution service not configured. Please contact support."
        
        # Local execution disabled for security - only allow AgentCore
        return "Error: Local code execution is disabled for security reasons. AgentCore must be enabled."
    
    def _format_result(self, result: Dict[str, Any], language: str) -> str:
        """Format execution result as a string."""
        status = result.get("status", "unknown")
        output = str(result.get("output", "") or "")
        
        if status == "success":
            response = f"[{language}] Execution successful\n\nOutput:\n{output}"
        else:
            response = f"[{language}] Execution failed\n\nError:\n{output}"
        
        # Include file info if present (with S3 URLs)
        files = result.get("files", [])
        if files:
            file_info = "\n\n📁 Generated files uploaded to storage:\n"
            for f in files:
                name = f.get('name', 'unknown')
                url = f.get('url', '')
                size = f.get('size', 0)
                if url:
                    file_info += f"- [{name}]({url}) ({size:,} bytes)\n"
                else:
                    file_info += f"- {name} ({size:,} bytes)\n"
            response += file_info
        
        return response
    
    def _execute_with_agentcore(
        self,
        interpreter,
        language: str,
        code: str,
        timeout: int
    ) -> Dict[str, Any]:
        """Execute code using AgentCore Code Interpreter."""
        from strands_tools.code_interpreter.models import ExecuteCodeAction
        
        # AgentCore only supports python/javascript/typescript
        # Wrap shell commands in Python subprocess
        if language == "shell":
            wrapped_code = (
                "import subprocess, sys\n"
                "result = subprocess.run(\n"
                f"    {code!r},\n"
                "    shell=False, capture_output=True, text=True,\n"
                f"    timeout={timeout}\n"
                ")\n"
                "sys.stdout.write(result.stdout)\n"
                "if result.stderr:\n"
                "    sys.stderr.write(result.stderr)\n"
                "if result.returncode != 0:\n"
                "    raise SystemExit(result.returncode)\n"
            )
            action = ExecuteCodeAction(
                type="executeCode",
                code=wrapped_code,
                language="python",
            )
        else:
            action = ExecuteCodeAction(
                type="executeCode",
                code=code,
                language=language,
            )
        result = interpreter.execute_code(action)
        
        # Result is a dict with 'output', 'error', 'files' etc.
        output = result.get("output", "")
        error = result.get("error", "")
        
        if error:
            return {
                "status": "error",
                "output": error,
                "files": [],
                "language": language,
            }
        
        # Process files from AgentCore and upload to S3
        raw_files = result.get("files", [])
        uploaded_files = self._process_agentcore_files(raw_files)
        
        return {
            "status": "success",
            "output": output,
            "files": uploaded_files,
            "language": language,
        }
    
    def _process_agentcore_files(self, files: List) -> List[Dict[str, Any]]:
        """
        Process files returned by AgentCore Code Interpreter and upload to S3.
        
        AgentCore files may contain:
        - 'name': filename
        - 'content': base64-encoded file content
        - 'data': raw bytes or base64 string
        - 'url': presigned URL to download from
        - 'type'/'content_type': MIME type
        """
        import base64
        import httpx
        
        uploaded_files = []
        
        if not self.user_id or not self.conversation_id:
            logger.warning("No user_id or conversation_id, returning raw file info")
            return files
        
        bucket_name = settings.s3_bucket_name
        if not bucket_name:
            logger.warning("No S3 bucket configured, returning raw file info")
            return files
        
        for file_info in files:
            try:
                if isinstance(file_info, dict):
                    filename = file_info.get("name", file_info.get("filename", f"output_{len(uploaded_files)}"))
                    content_type = file_info.get("content_type", file_info.get("type", self._get_content_type(filename)))
                    
                    file_bytes = None
                    
                    # Try to get file content from various possible fields
                    if "content" in file_info and file_info["content"]:
                        # Base64-encoded content
                        try:
                            file_bytes = base64.b64decode(file_info["content"])
                        except Exception:
                            file_bytes = file_info["content"].encode("utf-8") if isinstance(file_info["content"], str) else file_info["content"]
                    
                    elif "data" in file_info and file_info["data"]:
                        data = file_info["data"]
                        if isinstance(data, bytes):
                            file_bytes = data
                        elif isinstance(data, str):
                            try:
                                file_bytes = base64.b64decode(data)
                            except Exception:
                                file_bytes = data.encode("utf-8")
                    
                    elif "url" in file_info and file_info["url"]:
                        # File is at a URL — if it's already an S3 URL in our bucket, pass through
                        url = file_info["url"]
                        if bucket_name in url:
                            uploaded_files.append({
                                "name": filename,
                                "url": url,
                                "size": file_info.get("size", 0),
                                "content_type": content_type,
                            })
                            continue
                        
                        # Download from presigned URL
                        try:
                            resp = httpx.get(url, timeout=60)
                            resp.raise_for_status()
                            file_bytes = resp.content
                        except Exception as e:
                            logger.error(f"Failed to download file from {url}: {e}")
                            # Pass through the original URL
                            uploaded_files.append(file_info)
                            continue
                    
                    if file_bytes is None:
                        logger.warning(f"No content found for file: {filename}")
                        uploaded_files.append(file_info)
                        continue
                    
                    # Upload to S3
                    s3_key = f"{self.user_id}/{self.conversation_id}/outputs/{filename}"
                    self.s3_client.put_object(
                        Bucket=bucket_name,
                        Key=s3_key,
                        Body=file_bytes,
                        ContentType=content_type,
                    )
                    
                    file_url = f"https://{bucket_name}.s3.{settings.s3_region}.amazonaws.com/{s3_key}"
                    
                    uploaded_files.append({
                        "name": filename,
                        "url": file_url,
                        "size": len(file_bytes),
                        "content_type": content_type,
                    })
                    
                    logger.info(f"Uploaded AgentCore file to S3: {filename} ({len(file_bytes)} bytes)")
                    
                else:
                    # Unknown format, pass through
                    uploaded_files.append(file_info)
                    
            except Exception as e:
                logger.error(f"Failed to process AgentCore file: {e}", exc_info=True)
                uploaded_files.append(file_info)
        
        return uploaded_files
    
    def stop_session(self):
        """Stop the current Code Interpreter session."""
        if self._interpreter:
            try:
                self._interpreter.cleanup_platform()
            except Exception as e:
                logger.error(f"Error stopping session: {e}")
    
    def __del__(self):
        """Cleanup on destruction."""
        self.stop_session()
