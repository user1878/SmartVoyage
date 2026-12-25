import json
from datetime import datetime, date, timedelta
from decimal import Decimal

from mcp.server import FastMCP

from my_utils.spider_weather import connect_db
from my_utils.format import default_encoder, DateEncoder
from create_logger import logger
from config import Config

config = Config()

# TODO 1.创建天气service类
class WeatherService:
    # TODO 1.1 连接数据库
    def __init__(self):
        self.conn = connect_db()

    def execute_sql(self, sql):
        try:
            # TODO 1.2 执行SQL语句
            # dictionary=True保证cursor.fetchall返回字典列表
            cursor = self.conn.cursor(dictionary=True)
            logger.info(f"正在执行sql语句查询:{sql}")
            cursor.execute(sql)
            results = cursor.fetchall()
            cursor.close()
            # TODO 1.3 解析SQL语句查询结果
            # 对字典列表里的字典遍历
            for result in results:
                for key, value in result.items():
                    if isinstance(value, (datetime, date, timedelta, Decimal)):
                        result[key] = default_encoder(value)
            return json.dumps(
                {"status":"success", "data":results} if results
                else {"status":"no data", "message":"未找到天气数据，请确认城市和日期"},
                cls=DateEncoder, ensure_ascii=False
            )
        except Exception as e:
            logger.error(f"天气查询错误:{e}")
            return json.dumps({"status":"error", "message":str(e)}, ensure_ascii=False)



# TODO 2.创建天气mcp_server
def create_weather_mcp_server():
    # TODO 2.1 创建fastmcp对象
    weather_mcp = FastMCP(
        name='Weather_MCP',
        instructions="通过SQL语句查询指定城市天气，基于weather_data表",
        log_level="ERROR",
        host="127.0.0.1",
        port=8002,
    )
    # TODO 2.2 定义tool工具函数
    @weather_mcp.tool()
    def query_weather(sql:str) -> str:
        """
        根据SQL语句查询weather_data表
        :param sql: SQL语句
        :return: 查询结果
        """
        weather_service = WeatherService()
        return weather_service.execute_sql(sql)

    # TODO 2.3 运行mcp服务器
    logger.info(f"服务器名称: {weather_mcp.name}")
    logger.info(f"服务器描述: {weather_mcp.instructions}")

    try:
        logger.info("Weather_Mcp服务器已启动, 运行在http://127.0.0.1:8002")
        weather_mcp.run(transport="streamable-http")
    except Exception as e:
        logger.error(f"服务器启动失败: {e}")


if __name__ == '__main__':

    # service = WeatherService()
    # sql = "SELECT * FROM weather_data WHERE city='上海' limit 2"
    # sql = "SELECT * FROM weather_data WHERE city = '北京' AND fx_date BETWEEN '2026-11-16' AND '2026-11-18'"
    # print(service.execute_sql(sql))

    create_weather_mcp_server()