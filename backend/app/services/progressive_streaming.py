"""
Progressive Streaming - Intelligent content chunking for large responses.

Implements smart text chunking with sentence boundary detection,
minimum interval control, and metadata tracking for optimal UX.
"""

import logging
import asyncio
import re
from typing import AsyncGenerator, Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class ProgressiveStreaming:
    """
    Progressive streaming service for large content delivery.

    Splits large text content into chunks while respecting sentence
    boundaries and maintaining smooth streaming intervals.
    """

    def __init__(
        self,
        chunk_size: int = 10 * 1024,  # 10KB per chunk
        min_interval: float = 0.1,  # 100ms minimum between chunks
        sentence_boundary: bool = True,
    ):
        """
        Initialize progressive streaming service.

        Args:
            chunk_size: Maximum bytes per chunk
            min_interval: Minimum seconds between chunk sends
            sentence_boundary: Whether to respect sentence boundaries
        """
        self.chunk_size = chunk_size
        self.min_interval = min_interval
        self.sentence_boundary = sentence_boundary

        # Sentence boundary patterns
        self.sentence_pattern = re.compile(r'[.!?]+[\s\n]+')

        logger.info(
            f"ProgressiveStreaming initialized: chunk_size={chunk_size}, "
            f"min_interval={min_interval}s"
        )

    async def stream_large_content(
        self,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Stream large content as progressive chunks.

        Args:
            content: Text content to stream
            metadata: Optional metadata to include with chunks

        Yields:
            Chunk dicts with content and metadata
        """
        if not content:
            return

        # Split into chunks
        chunks = self._create_chunks(content)
        total_chunks = len(chunks)

        logger.info(f"Streaming {len(content)} bytes in {total_chunks} chunks")

        # Stream chunks with intervals
        for i, chunk in enumerate(chunks):
            yield {
                "type": "text_chunk",
                "data": {
                    "content": chunk,
                    "chunk_index": i,
                    "total_chunks": total_chunks,
                    "is_final": i == total_chunks - 1,
                    "metadata": metadata or {},
                    "timestamp": datetime.utcnow().isoformat(),
                }
            }

            # Wait before sending next chunk (except for last one)
            if i < total_chunks - 1:
                await asyncio.sleep(self.min_interval)

    def _create_chunks(self, content: str) -> list[str]:
        """
        Split content into chunks respecting sentence boundaries.

        Args:
            content: Text content

        Returns:
            List of text chunks
        """
        if not content:
            return []

        content_bytes = content.encode('utf-8')
        if len(content_bytes) <= self.chunk_size:
            # Content fits in single chunk
            return [content]

        chunks = []

        if self.sentence_boundary:
            # Split by sentences
            sentences = self._split_sentences(content)
            chunks = self._group_sentences_into_chunks(sentences)
        else:
            # Simple byte-based chunking
            chunks = self._chunk_by_bytes(content)

        return chunks

    def _split_sentences(self, content: str) -> list[str]:
        """
        Split content into sentences.

        Args:
            content: Text content

        Returns:
            List of sentences
        """
        # Split by sentence boundaries
        parts = self.sentence_pattern.split(content)

        # Reconstruct sentences with their terminators
        sentences = []
        matches = list(self.sentence_pattern.finditer(content))

        if not matches:
            # No sentence boundaries found, return as single sentence
            return [content]

        # Add sentences with their terminators
        last_end = 0
        for match in matches:
            sentence = content[last_end:match.end()].strip()
            if sentence:
                sentences.append(sentence)
            last_end = match.end()

        # Add remaining content
        if last_end < len(content):
            remaining = content[last_end:].strip()
            if remaining:
                sentences.append(remaining)

        return sentences

    def _group_sentences_into_chunks(self, sentences: list[str]) -> list[str]:
        """
        Group sentences into chunks respecting size limits.

        Args:
            sentences: List of sentences

        Returns:
            List of text chunks
        """
        chunks = []
        current_chunk = []
        current_size = 0

        for sentence in sentences:
            sentence_bytes = len(sentence.encode('utf-8'))

            # Check if adding this sentence exceeds chunk size
            if current_size + sentence_bytes > self.chunk_size and current_chunk:
                # Finalize current chunk
                chunks.append(' '.join(current_chunk))
                current_chunk = [sentence]
                current_size = sentence_bytes
            else:
                # Add to current chunk
                current_chunk.append(sentence)
                current_size += sentence_bytes

        # Add final chunk
        if current_chunk:
            chunks.append(' '.join(current_chunk))

        return chunks

    def _chunk_by_bytes(self, content: str) -> list[str]:
        """
        Simple byte-based chunking without sentence awareness.

        Args:
            content: Text content

        Returns:
            List of text chunks
        """
        chunks = []
        content_bytes = content.encode('utf-8')
        total_bytes = len(content_bytes)

        offset = 0
        while offset < total_bytes:
            # Extract chunk
            chunk_bytes = content_bytes[offset:offset + self.chunk_size]
            chunks.append(chunk_bytes.decode('utf-8', errors='ignore'))
            offset += self.chunk_size

        return chunks

    async def stream_with_backpressure(
        self,
        content: str,
        backpressure_func: Optional[callable] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Stream content with backpressure control.

        Allows consumer to control flow rate by providing a backpressure
        function that returns True when ready for next chunk.

        Args:
            content: Text content to stream
            backpressure_func: Async function that returns True when ready

        Yields:
            Chunk dicts
        """
        chunks = self._create_chunks(content)
        total_chunks = len(chunks)

        for i, chunk in enumerate(chunks):
            # Wait for consumer to be ready (backpressure)
            if backpressure_func:
                while not await backpressure_func():
                    await asyncio.sleep(0.01)  # 10ms check interval

            yield {
                "type": "text_chunk",
                "data": {
                    "content": chunk,
                    "chunk_index": i,
                    "total_chunks": total_chunks,
                    "is_final": i == total_chunks - 1,
                }
            }

            # Minimum interval
            await asyncio.sleep(self.min_interval)


class FirstResponseGuarantee:
    """
    Ensures first response is sent within a specified timeout.

    Prevents user from waiting too long without feedback.
    """

    def __init__(self, timeout: float = 2.0):
        """
        Initialize first response guarantee.

        Args:
            timeout: Maximum seconds before first response
        """
        self.timeout = timeout
        self.first_sent = False
        self.start_time: Optional[datetime] = None

    def start(self):
        """Start the timer."""
        self.start_time = datetime.now()
        self.first_sent = False

    def mark_sent(self):
        """Mark that first response has been sent."""
        self.first_sent = True

    async def ensure_first_response(self, send_callback: callable):
        """
        Ensure first response within timeout.

        Args:
            send_callback: Async function to send initial response
        """
        if not self.start_time:
            self.start()

        # Wait for timeout
        await asyncio.sleep(self.timeout)

        # If no response sent yet, send a thinking indicator
        if not self.first_sent:
            logger.info(f"Sending initial response after {self.timeout}s timeout")
            await send_callback({
                "type": "thinking",
                "data": {
                    "content": "Processing your request...",
                    "timeout_triggered": True,
                }
            })
            self.mark_sent()

    def get_elapsed(self) -> float:
        """Get elapsed time since start."""
        if not self.start_time:
            return 0.0
        return (datetime.now() - self.start_time).total_seconds()


class StreamBuffer:
    """
    Buffer for accumulating streaming content before chunking.

    Useful for incremental LLM streaming where tokens arrive one at a time.
    """

    def __init__(
        self,
        flush_size: int = 1024,  # Flush when buffer reaches this size
        flush_interval: float = 0.5,  # Or after this many seconds
    ):
        """
        Initialize stream buffer.

        Args:
            flush_size: Bytes threshold for auto-flush
            flush_interval: Time threshold for auto-flush
        """
        self.flush_size = flush_size
        self.flush_interval = flush_interval
        self.buffer = []
        self.buffer_size = 0
        self.last_flush = datetime.now()

    def add(self, text: str):
        """
        Add text to buffer.

        Args:
            text: Text to add
        """
        self.buffer.append(text)
        self.buffer_size += len(text.encode('utf-8'))

    def should_flush(self) -> bool:
        """
        Check if buffer should be flushed.

        Returns:
            True if should flush
        """
        # Size threshold
        if self.buffer_size >= self.flush_size:
            return True

        # Time threshold
        elapsed = (datetime.now() - self.last_flush).total_seconds()
        if elapsed >= self.flush_interval:
            return True

        return False

    def flush(self) -> str:
        """
        Flush buffer and return accumulated text.

        Returns:
            Accumulated text
        """
        text = ''.join(self.buffer)
        self.buffer.clear()
        self.buffer_size = 0
        self.last_flush = datetime.now()
        return text

    def get_size(self) -> int:
        """Get current buffer size in bytes."""
        return self.buffer_size

    def is_empty(self) -> bool:
        """Check if buffer is empty."""
        return len(self.buffer) == 0
