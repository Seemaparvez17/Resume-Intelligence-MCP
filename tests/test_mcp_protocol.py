
"""Integration tests for the Resume Intelligence MCP protocol."""

import asyncio

from fastmcp import Client

from resume_intelligence.server import mcp


async def check_mcp_tools():
    """Verify MCP tool discovery, execution, and evidence trace output."""
    async with Client(mcp) as client:
        tools = await client.list_tools()

        tool_names = {tool.name for tool in tools}

        assert "analyze_resume" in tool_names
        assert "compare_resume_versions" in tool_names
        assert "analyze_structured_resume" in tool_names

        result = await client.call_tool(
            "analyze_resume",
            {
                "resume_text": """
Jane Doe

Summary:
Computer Science researcher focused on AI security.

Skills:
Python, PyTorch
""",
                "job_description": """
Requirements:
- Experience with Python
- Experience with Kubernetes
""",
                "job_title": "AI Engineer Intern",
            },
        )

        assert not result.is_error
        assert result.content

        response_text = "\n".join(
            item.text
            for item in result.content
            if hasattr(item, "text")
        )

        assert "AI Engineer Intern" in response_text
        assert "evidence_traces" in response_text
        assert "source_section" in response_text
        assert "Python" in response_text
        assert "Kubernetes" in response_text
        assert "no_evidence" in response_text


def test_mcp_client_can_discover_and_call_tools():
    asyncio.run(check_mcp_tools())
