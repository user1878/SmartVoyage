import requests
import json
import gzip

# 配置
API_KEY = '6780caa6283f47798be9fe455341b6dd'
# 北京30天预报
url = "https://kv6aq2tq34.re.qweatherapi.com/v7/weather/30d?location=101010100"

# 构建请求头
headers = {
    "X-QW-Api-Key": API_KEY,
    "Accept-Encoding": "gzip", # 请求gzip，但不强制
}

try:
    print("正在请求API")
    # 获取响应
    response = requests.get(url, headers=headers, timeout=10)
    # 提取数据
    data = response.text
    # 解析json为python字典
    json_data = json.loads(data)
    print("直接解析成功")
    print(json_data)
except Exception as e:
    print(f"直接解析失败 {e}")

