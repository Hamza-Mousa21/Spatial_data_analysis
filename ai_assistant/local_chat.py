
import asyncio
import requests
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters


PROJECT_DIR = Path(__file__).resolve().parent.parent
SERVER_PATH = PROJECT_DIR / "ai_assistant" / "mcp_server.py"

MODEL = "qwen3:4b"
OLLAMA_URL = "http://localhost:11434/api/chat"


def ask_model(messages, tools):
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": messages,
            "tools": tools,
            "stream": False
        },
        timeout=180
    )

    response.raise_for_status()
    return response.json()["message"]


async def main():

    server = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)]
    )

    async with Client(server) as client:

        mcp_tools = await client.list_tools()

        tools = []

        for tool in mcp_tools.tools:
            tools.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.input_schema
                }
            })

        print("Nablus Waste GIS AI Assistant")
        print("اكتب exit للخروج.\n")

        messages = [
            {
                "role": "system",
                "content": (
                    "أنت مساعد ذكي متخصص في مشروع إدارة النفايات في نابلس. "
                    "أجب باللغة العربية وبأسلوب واضح ومختصر. "
                    "استخدم أدوات GIS عندما يحتاج السؤال إلى بيانات فعلية من المشروع. "
                    "لا تخترع أرقامًا أو نتائج غير موجودة في البيانات."
                )
            }
        ]

        while True:

            question = input("أنت: ").strip()

            if question.lower() in ["exit", "quit"]:
                break

            if not question:
                continue

            messages.append({
                "role": "user",
                "content": question
            })

            try:
                for _ in range(5):

                    answer = ask_model(messages, tools)
                    messages.append(answer)

                    tool_calls = answer.get("tool_calls", [])

                    if not tool_calls:
                        print("\nالمساعد:", answer.get("content", ""))
                        print()
                        break

                    for call in tool_calls:

                        name = call["function"]["name"]
                        arguments = call["function"]["arguments"]

                        print(f"\n[Using tool: {name}]")

                        result = await client.call_tool(
                            name,
                            arguments
                        )

                        result_text = "\n".join(
                            item.text
                            for item in result.content
                            if hasattr(item, "text")
                        )

                        messages.append({
                            "role": "tool",
                            "tool_name": name,
                            "content": result_text
                        })

                else:
                    print("وصلنا للحد الأقصى من استدعاءات الأدوات.")

            except Exception as error:
                print("\nError:", error)

        print("\nتم إنهاء المحادثة.")


if __name__ == "__main__":
    asyncio.run(main())
