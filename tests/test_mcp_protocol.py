
"""Integration tests for the Resume Intelligence MCP protocol."""

import asyncio

from fastmcp import Client

from resume_intelligence.server import mcp


async def check_mcp_tools():
    """Verify that an MCP client can discover and call server tools."""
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


def test_mcp_client_can_discover_and_call_tools():
    asyncio.run(check_mcp_tools())
