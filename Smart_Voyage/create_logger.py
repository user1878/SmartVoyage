import logging
import os

from config import Config

config = Config()

def setup_logger(name, log_file="logs/app.log"):
    # TODO 1.创建日志文件夹
    # exist_ok=True不存在则创建,已存在也不报错
    os.makedirs(os.path.dirname(log_file), exist_ok=True)

    # TODO 2.获取日志记录器
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)
    # 防止重复输出的关键
    logger.propagate = False

    # TODO 3.定义日志格式
    formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")

    # TODO 4.创建控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    # 每个日志处理器可以单独设置日志级别，但是这个日志级别必须高于或等于处理器级别
    console_handler.setLevel(logging.INFO)

    # TODO 5.创建文件处理器
    file_handler = logging.FileHandler(filename=log_file, encoding="utf-8", mode="a")
    file_handler.setFormatter(formatter)
    file_handler.setLevel(logging.DEBUG)

    # TODO 6.将处理器添加到日志记录器中
    if not logger.handlers: # 防止重复添加
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)

    return logger

logger = setup_logger(name="Smart_Voyage", log_file=config.log_file)