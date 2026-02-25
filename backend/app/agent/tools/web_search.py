"""
Web Search Tool for Zmead AI Agent.
Uses Amazon Nova 2 Lite Web Grounding for web search with citations.
"""

import logging
import boto3
from botocore.config import Config
from typing import Optional
from strands import tool

logger = logging.getLogger(__name__)


class WebSearchTool:
    """
    Tool for web search using Amazon Nova 2 Lite Web Grounding.
    
    Nova Web Grounding searches the web and returns responses with
    inline citations. Data never leaves AWS infrastructure.
    """
    
    # Nova 2 Lite model ID for web grounding
    NOVA_MODEL_ID = "us.amazon.nova-2-lite-v1:0"
    
    def __init__(
        self,
        region: str = "us-east-1",  # Web Grounding only available in US regions
    ):
        """
        Initialize the Web Search tool.
        
        Args:
            region: AWS region (must be US region for web grounding)
        """
        # Web Grounding requires US region
        self.region = region if region.startswith("us-") else "us-east-1"
        self._client = None
    
    @property
    def client(self):
        """Lazy initialization of Bedrock client."""
        if self._client is None:
            self._client = boto3.client(
                "bedrock-runtime",
                region_name=self.region,
                config=Config(read_timeout=300),  # Extended timeout for web search
            )
        return self._client
    
    @tool
    def search(
        self,
        query: str,
        detailed: bool = True,
    ) -> str:
        """
        Search the web for information using Nova Web Grounding.
        
        Use this tool to find current information on any topic.
        Results include inline citations from web sources.
        Data stays within AWS infrastructure for security.
        
        Args:
            query: The search query or question to research
            detailed: If True, ask for comprehensive information (default True)
        
        Returns:
            A string containing the search results with inline citations.
        """
        try:
            logger.info(f"Web search query: {query}")
            
            # Construct the prompt for web grounding
            if detailed:
                prompt = f"Please search the web and provide comprehensive, up-to-date information about: {query}\n\nInclude relevant details, facts, and cite your sources."
            else:
                prompt = f"Search the web for: {query}"
            
            # Tool config for Nova Web Grounding
            tool_config = {
                "tools": [{
                    "systemTool": {
                        "name": "nova_grounding"
                    }
                }]
            }
            
            # Call Nova 2 Lite with web grounding
            response = self.client.converse(
                modelId=self.NOVA_MODEL_ID,
                messages=[{
                    "role": "user",
                    "content": [{"text": prompt}]
                }],
                toolConfig=tool_config,
            )
            
            # Parse response with citations
            output = self._parse_response(response)
            
            logger.info(f"Web search completed, response length: {len(output)}")
            return output
            
        except Exception as e:
            logger.error(f"Web search error: {e}", exc_info=True)
            return f"Error searching for '{query}': {str(e)}"
    
    def _parse_response(self, response: dict) -> str:
        """
        Parse Nova response and extract text with citations.
        
        Args:
            response: The Bedrock converse response
            
        Returns:
            Formatted string with text and citations
        """
        output_parts = []
        citations_list = []
        citation_index = 1
        
        try:
            content_list = response.get("output", {}).get("message", {}).get("content", [])
            
            for content in content_list:
                if "text" in content:
                    text = content["text"]
                    output_parts.append(text)
                    
                    # Check for inline citations in this content block
                    if "citationsContent" in content:
                        citations = content["citationsContent"].get("citations", [])
                        for citation in citations:
                            location = citation.get("location", {})
                            web_info = location.get("web", {})
                            url = web_info.get("url", "")
                            domain = web_info.get("domain", "")
                            
                            if url:
                                citations_list.append({
                                    "index": citation_index,
                                    "url": url,
                                    "domain": domain,
                                })
                                citation_index += 1
                
                elif "citationsContent" in content:
                    # Standalone citations block
                    citations = content["citationsContent"].get("citations", [])
                    for citation in citations:
                        location = citation.get("location", {})
                        web_info = location.get("web", {})
                        url = web_info.get("url", "")
                        domain = web_info.get("domain", "")
                        
                        if url:
                            output_parts.append(f" [{url}]")
                            citations_list.append({
                                "index": citation_index,
                                "url": url,
                                "domain": domain,
                            })
                            citation_index += 1
            
            # Combine output
            result = "".join(output_parts)
            
            # Append citations summary if we have any
            if citations_list:
                result += "\n\n---\n**Sources:**\n"
                for cite in citations_list:
                    domain = cite["domain"] or self._extract_domain(cite["url"])
                    result += f"- [{domain}]({cite['url']})\n"
            
            return result if result else "No results found."
            
        except Exception as e:
            logger.error(f"Error parsing response: {e}")
            return str(response)
    
    def _extract_domain(self, url: str) -> str:
        """Extract domain name from URL."""
        if not url:
            return ""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            domain = parsed.netloc
            if domain.startswith("www."):
                domain = domain[4:]
            return domain
        except Exception:
            return url
