"""
Web Deployment Tool for Zmead AI Agent.
Deploys HTML/web pages to S3 static website hosting.
"""

import logging
import uuid
import base64
from typing import Dict, Any, List, Optional
from strands import tool
import boto3

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class WebDeploymentTool:
    """
    Tool for deploying web pages to S3 static website hosting.
    
    Creates and deploys HTML pages with associated assets,
    returning a public access URL.
    """
    
    def __init__(
        self,
        user_id: str,
        conversation_id: str,
    ):
        """
        Initialize the Web Deployment tool.
        
        Args:
            user_id: User identifier for directory structure
            conversation_id: Conversation identifier for directory structure
        """
        self.user_id = user_id
        self.conversation_id = conversation_id
        self._s3_client = None
    
    @property
    def s3_client(self):
        """Lazy initialization of S3 client with proper region configuration."""
        if self._s3_client is None:
            from botocore.config import Config as BotoConfig
            boto_config = BotoConfig(
                signature_version='s3v4',
                s3={'addressing_style': 'virtual'}
            )
            
            # Check if explicit credentials are provided (local development)
            # If not, let boto3 use IAM role credentials (AgentCore Runtime)
            if settings.aws_access_key_id and settings.aws_secret_access_key:
                self._s3_client = boto3.client(
                    "s3",
                    aws_access_key_id=settings.aws_access_key_id,
                    aws_secret_access_key=settings.aws_secret_access_key,
                    region_name=settings.s3_region,
                    config=boto_config,
                )
            else:
                # Use default credential chain (IAM role in AgentCore Runtime)
                self._s3_client = boto3.client(
                    "s3",
                    region_name=settings.s3_region,
                    config=boto_config,
                )
        return self._s3_client
    
    @tool(name="deploy_webpage")
    def deploy(
        self,
        html_content: str,
        title: Optional[str] = None,
        css_content: Optional[str] = None,
        js_content: Optional[str] = None,
        assets: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """
        Deploy a web page to S3 static website hosting.
        
        Use this tool to create and deploy a web page that users can
        access via a public URL. You can include HTML, CSS, JavaScript,
        and other assets like images.
        
        Args:
            html_content: The HTML content of the page
            title: Optional title for the deployment (used in URL path)
            css_content: Optional CSS styles to include
            js_content: Optional JavaScript code to include
            assets: Optional list of additional assets with filename, content, and content_type
        
        Returns:
            A string describing the deployed webpage with its URL.
        """
        try:
            # Generate deployment ID
            deployment_id = str(uuid.uuid4())[:8]
            deployment_path = f"{self.user_id}/{self.conversation_id}/web/{deployment_id}"
            bucket_name = settings.s3_bucket_name
            
            deployed_files = []
            
            # Process HTML content - inject CSS and JS if provided
            final_html = self._process_html(html_content, css_content, js_content)
            
            # Upload index.html
            html_key = f"{deployment_path}/index.html"
            self.s3_client.put_object(
                Bucket=bucket_name,
                Key=html_key,
                Body=final_html.encode("utf-8"),
                ContentType="text/html",
            )
            html_url = f"https://{bucket_name}.s3.{settings.s3_region}.amazonaws.com/{html_key}"
            deployed_files.append("index.html")
            
            # Upload separate CSS file if provided and large
            if css_content and len(css_content) > 10000:
                css_key = f"{deployment_path}/assets/styles.css"
                self.s3_client.put_object(
                    Bucket=bucket_name,
                    Key=css_key,
                    Body=css_content.encode("utf-8"),
                    ContentType="text/css",
                )
                deployed_files.append("assets/styles.css")
            
            # Upload separate JS file if provided and large
            if js_content and len(js_content) > 10000:
                js_key = f"{deployment_path}/assets/script.js"
                self.s3_client.put_object(
                    Bucket=bucket_name,
                    Key=js_key,
                    Body=js_content.encode("utf-8"),
                    ContentType="application/javascript",
                )
                deployed_files.append("assets/script.js")
            
            # Upload additional assets
            if assets:
                for asset in assets:
                    asset_content = asset.get("content", "")
                    if isinstance(asset_content, str):
                        try:
                            asset_bytes = base64.b64decode(asset_content)
                        except Exception:
                            asset_bytes = asset_content.encode("utf-8")
                    else:
                        asset_bytes = asset_content
                    
                    asset_filename = asset.get("filename", f"asset_{uuid.uuid4()[:8]}")
                    asset_key = f"{deployment_path}/assets/{asset_filename}"
                    asset_content_type = asset.get("content_type", "application/octet-stream")
                    
                    self.s3_client.put_object(
                        Bucket=bucket_name,
                        Key=asset_key,
                        Body=asset_bytes,
                        ContentType=asset_content_type,
                    )
                    deployed_files.append(f"assets/{asset_filename}")
            
            # Generate the public URL
            public_url = f"https://{bucket_name}.s3.{settings.s3_region}.amazonaws.com/{deployment_path}/index.html"
            
            logger.info(f"Deployed web page: {public_url}")
            
            return (
                f"Web page deployed successfully!\n"
                f"URL: {public_url}\n"
                f"Deployment ID: {deployment_id}\n"
                f"Files deployed: {', '.join(deployed_files)}"
            )
            
        except Exception as e:
            logger.error(f"Deployment error: {e}", exc_info=True)
            return f"Error deploying web page: {str(e)}"
    
    def _process_html(
        self,
        html_content: str,
        css_content: Optional[str],
        js_content: Optional[str],
    ) -> str:
        """Process HTML and optionally inject CSS/JS."""
        # If HTML doesn't have proper structure, wrap it
        if "<html" not in html_content.lower():
            html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Zmead Deployment</title>
</head>
<body>
{html_content}
</body>
</html>"""
        
        # Inject CSS if provided and small enough to inline
        if css_content and len(css_content) <= 10000:
            if "</head>" in html_content:
                style_tag = f"<style>\n{css_content}\n</style>\n</head>"
                html_content = html_content.replace("</head>", style_tag)
            else:
                html_content = f"<style>\n{css_content}\n</style>\n{html_content}"
        
        # Inject JS if provided and small enough to inline
        if js_content and len(js_content) <= 10000:
            if "</body>" in html_content:
                script_tag = f"<script>\n{js_content}\n</script>\n</body>"
                html_content = html_content.replace("</body>", script_tag)
            else:
                html_content = f"{html_content}\n<script>\n{js_content}\n</script>"
        
        return html_content
