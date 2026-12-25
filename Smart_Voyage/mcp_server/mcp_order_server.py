from mcp.server import FastMCP
from create_logger import logger

def create_order_mcp_server():
    # TODO 1.创建fastmcp对象
    order_mcp = FastMCP(
        name="OrderMCP",
        instructions="根据用户提供的必要信息，预定机票，火车票，演唱会门票",
        log_level="ERROR",
        host="127.0.0.1",
        port=8003,
    )
    # TODO 2.定义tool工具函数
    @order_mcp.tool()
    def order_train(departure_date: str, train_number: str, seat_type: str, number: int) -> str:
        """
        根据用户提供的出发日期，车次号，座位类型，订票数量预定火车票
        :param departure_date: 出发日期，例如 "2026-11-16"
        :param train_number: 车次号，例如 "G346"
        :param seat_type: 座位类型，例如 "二等座"
        :param number: 订票数量
        :return: 预定结果
        """
        logger.info(f"正在订购火车票:{departure_date}, {train_number}, {seat_type}, {number}")
        logger.info("恭喜您，火车票预定成功")
        return "恭喜您，火车票预定成功"

    @order_mcp.tool()
    def order_flight(departure_date: str, flight_number: str, seat_type: str, number: int) -> str:
        """
        根据用户提供的出发日期，航班号，座位类型，订票数量预定机票
        :param departure_date: 出发日期，例如 "2026-11-16"
        :param flight_number: 航班号，例如 "CA6557"
        :param seat_type: 座位类型，例如 "经济舱"
        :param number: 订票数量
        :return: 预定结果
        """
        logger.info(f"正在预定机票：:{departure_date}, {flight_number}, {seat_type}, {number}")
        logger.info("恭喜您，机票预定成功")
        return "恭喜您，机票预定成功"

    @order_mcp.tool()
    def order_concert(start_date: str, artist: str, venue: str, seat_type: str, number: int) -> str:
        """
        根据用户提供的开始日期，艺人，场所，座位类型，订票数量预定演唱会门票
        :param start_date: 开始日期，例如 "2026-11-16"
        :param artist: 艺人，例如 "周杰伦"
        :param venue:  场所，例如 "上海体育馆"
        :param seat_type: 座位类型，例如 "看台"
        :param number: 订票数量
        :return: 预定结果
        """
        logger.info(f"正在预定演唱会门票:{start_date}, {artist}, {venue}, {seat_type}, {number}")
        logger.info("恭喜您，演唱会门票预定成功")
        return "恭喜您，演唱会门票预定成功"

    # TODO 3.启动mcp服务器
    try:
        logger.info(f"MCP服务器名称: {order_mcp.name}")
        logger.info(f"MCP服务器描述: {order_mcp.instructions}")
        logger.info("MCP服务器已启动，运行在http://127.0.0.1:8003/mcp")
        order_mcp.run("streamable-http")

    except Exception as e:
        logger.error(f"启动服务器时发生错误: {e}")

if __name__ == "__main__":
    create_order_mcp_server()