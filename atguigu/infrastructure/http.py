import asyncio

from httpx import AsyncClient


http_client: AsyncClient | None = None
# async def create_http_client() -> AsyncClient:
#     global http_client

def init_http_client():
    global http_client
    http_client = AsyncClient(timeout=10.0,trust_env=False,headers={
            "accept": "application/json",
        },) # 不要读取 HTTP_PROXY / HTTPS_PROXY / ALL_PROXY 等环境变量


async def close_http_client():
    await http_client.aclose()

async def main():
    init_http_client()

    response = await http_client.get(url="http://10.211.55.4:18081/users/u1001/orders")
    print(response.json())
    # print("status_code:", response.status_code)
    # print("response_text:", response.text)
    #
    # try:
    #     data = response.json()
    #     print("json:", data)
    # except Exception as e:
    #     print("JSON 解析失败:", e)

if __name__ == "__main__":
    asyncio.run(main())

