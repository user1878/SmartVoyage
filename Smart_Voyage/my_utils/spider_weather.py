import gzip
import json
import time
from datetime import datetime, timedelta
import schedule

import mysql.connector
import pytz
import requests

from config import Config
from create_logger import logger

config = Config()

# TODO 1.API基本配置和数据库配置
API_KEY = "6780caa6283f47798be9fe455341b6dd"
BASE_URL = "https://kv6aq2tq34.re.qweatherapi.com/v7/weather/30d"

# 城市编码映射表
city_codes = {
    "北京": "101010100",
    "上海": "101020100",
    "广州": "101280101",
    "深圳": "101280601"
}
TZ = pytz.timezone('Asia/Shanghai') # 使用上海时区

# MySQL配置
db_config = {
    "host": config.host, # 连接地址
    "user": config.user, # 用户名
    "password": config.password, # 密码
    "database": config.database, # 数据库名称
    "charset": "utf8mb4", # 字符编码方式
}

# TODO 2.连接数据库
def connect_db():
    logger.info(f"正在连接 MySQL 数据库{config.database}")
    db = mysql.connector.connect(**db_config)
    logger.info(f"成功连接 MySQL 数据库{config.database}")
    return db

# TODO 3.爬取数据
def fetch_weather_data(city, location):
    # 构建url
    url = f"{BASE_URL}?location={location}"
    # 构建请求头
    headers = {
        "X-QW-Api-Key": API_KEY,
        "Accept-Encoding": "gzip"
    }
    # 获取响应
    logger.info("正在请求天气API")
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status() # 有HTTP错误时抛出
        logger.info("成功获取天气数据")
        # 检查是否需要解压缩
        if response.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(response.content)
        else:
            data = response.text
        return json.loads(data)
    # 报错处理
    except requests.RequestException as e:
        logger.error(f"请求 {city} 天气数据失败: {e}")
        return None
    except json.JSONDecodeError as e:
        logger.error(f"{city} JSON 解析错误: {e}, 响应内容: {response.text[:500]}...")
        return None
    except gzip.BadGzipFile as e:
        logger.error(f"{city} 数据未正确解压，尝试直接解析: {response.text[:500]}...")
        return json.loads(response.text) if response.text else None

# TODO 4.查询数据更新时间
def get_latest_update_time(cursor, city):
    logger.info(f"正在查询 {city} 天气数据的最新更新时间")
    # 查询weather中city最近(最大)的更新日期
    # 参数化查询，把占位符和参数分开传，驱动会自动处理转义和引号
    # 参数用元组 (city,) 传入，逗号不能省，否则 (city) 只是一个带括号的字符串
    cursor.execute(
        "SELECT max(update_time) FROM weather_data WHERE city = %s;", (city,)
    )
    # fetchone()获取查询结果集合的下一行(元组形式)
    result = cursor.fetchone()[0]
    logger.info(f"{city} 的天气数据最新更新时间为 {result}")
    return result

# TODO 5.是否需要更新
def should_update_data(latest_update_time, force_update=False):
    # 最近更新时间为空
    if latest_update_time is None:
        return True
    # 强制更新
    if force_update:
        return True
    # 时区问题:确保 latest_update_time 有时区信息
    if latest_update_time and latest_update_time.tzinfo is None:
        latest_update_time = latest_update_time.replace(tzinfo=TZ)
    # 获取当前时间
    current_time = datetime.now(TZ)
    # 最新更新时间距离当前时间是否超过一天
    return (current_time - latest_update_time) > timedelta(days=1)

# TODO 6.存储数据
def store_weather_data(conn, cursor, city, data):
    # 1.数据校验
    if not data or data.get("code") != "200":
        logger.error(f"{city} 数据无效，跳过存储")
        return

    # 2.提取每日数据
    daily_data = data.get("daily", [])

    # 3.提取更新时间
    # fromisoformat(...):把 ISO 8601 字符串(形如"2025-07-28T14:52+08:00")解析成 datetime 对象
    # replace(tzinfo=TZ):强制设置时区
    update_time = datetime.fromisoformat(data.get("updateTime")).replace(tzinfo=TZ)

    # 逐天处理
    try:
        for day in daily_data:
            # 4.提取预测日期
            # fxDate 是 "2025-07-28" 这种字符串，strptime 解析成 datetime 对象，.date() 只保留日期部分（去掉时间）
            fx_date = datetime.strptime(day.get("fxDate"), "%Y-%m-%d").date()

            # 5.构建values元组
            values = (
                city, fx_date,
                day.get("sunrise"), day.get("sunset"),
                day.get("moonrise"), day.get("moonset"),
                day.get("moonPhase"), day.get("moonPhaseIcon"),
                day.get("tempMax"), day.get("tempMin"),
                day.get("iconDay"), day.get("textDay"),
                day.get("iconNight"), day.get("textNight"),
                day.get("wind360Day"), day.get("windDirDay"), day.get("windScaleDay"), day.get("windSpeedDay"),
                day.get("wind360Night"), day.get("windDirNight"), day.get("windScaleNight"), day.get("windSpeedNight"),
                day.get("precip"), day.get("uvIndex"),
                day.get("humidity"), day.get("pressure"),
                day.get("vis"), day.get("cloud"),
                update_time
            )
            # 6.构建SQL语句
            # DUPLICATE KEY表示数据库在插入或更新数据时，某个必须唯一的字段（主键或唯一索引）出现了重复值，从而触发唯一性约束错误
            # ON DUPLICATE KEY UPDATE 出现DUPLICATE KEY时不报错，而是执行 UPDATE 部分，用新值覆盖旧值，但不会改变UNIQUE KEY。
            # 不存在则插入，存在则更新，UPSERT思想
            insert_sql = """
            INSERT INTO weather_data (
                city, fx_date, sunrise, sunset, moonrise, moonset, moon_phase, moon_phase_icon,
                temp_max, temp_min, icon_day, text_day, icon_night, text_night,
                wind360_day, wind_dir_day, wind_scale_day, wind_speed_day,
                wind360_night, wind_dir_night, wind_scale_night, wind_speed_night,
                precip, uv_index, humidity, pressure, vis, cloud, update_time
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                sunrise = VALUES(sunrise), sunset = VALUES(sunset), moonrise = VALUES(moonrise),
                moonset = VALUES(moonset), moon_phase = VALUES(moon_phase), moon_phase_icon = VALUES(moon_phase_icon),
                temp_max = VALUES(temp_max), temp_min = VALUES(temp_min), icon_day = VALUES(icon_day),
                text_day = VALUES(text_day), icon_night = VALUES(icon_night), text_night = VALUES(text_night),
                wind360_day = VALUES(wind360_day), wind_dir_day = VALUES(wind_dir_day), wind_scale_day = VALUES(wind_scale_day),
                wind_speed_day = VALUES(wind_speed_day), wind360_night = VALUES(wind360_night),
                wind_dir_night = VALUES(wind_dir_night), wind_scale_night = VALUES(wind_scale_night),
                wind_speed_night = VALUES(wind_speed_night), precip = VALUES(precip), uv_index = VALUES(uv_index),
                humidity = VALUES(humidity), pressure = VALUES(pressure), vis = VALUES(vis),
                cloud = VALUES(cloud), update_time = VALUES(update_time)
            """

            # 7.执行SQL语句
            cursor.execute(insert_sql, values)
            logger.info(f"{city} {fx_date} 天气数据写入/更新成功: {day.get('textDay')}, 影响行数: {cursor.rowcount}")

        # 循环外统一 commit 这样要么全部成功，要么全部回滚，保证同一批数据的一致性。
        conn.commit()
        logger.info(f"{city} 数据提交完成")

    except mysql.connector.Error as e:
        logger.error(f"{city} 数据库错误: {e}")
        conn.rollback()
        logger.info(f"{city} 数据回滚")

# TODO 7.更新数据
def update_weather_data(force_update=False):
    # 连接数据库
    conn = connect_db()
    cursor = conn.cursor()

    for city, location in city_codes.items():
        # 获取最新更新时间
        latest_time = get_latest_update_time(cursor, city)
        # 判断是否需要更新
        if should_update_data(latest_time, force_update):
            logger.info(f"正在更新 {city} 天气数据")
            data = fetch_weather_data(city, location)
            store_weather_data(conn, cursor, city, data)
            logger.info(f"{city} 天气数据更新成功")
        else:
            logger.info(f"{city} 天气数据已为最新，无需更新。最近更新时间: {latest_time}")

    cursor.close()
    conn.close()


# TODO 8.定时更新
def setup_scheduler():
    # 设定每天北京时间 1:00 (对应 PDT 前一天的 16:00 (夏令时)) 执行更新天气数据
    schedule.every().day.at("16:00").do(update_weather_data)
    while True:
        schedule.run_pending()
        time.sleep(60)


if __name__ == '__main__':

    # 测试连接数据库
    # db = connect_db()
    # print(db.is_connected())
    # print("数据库连接成功")
    # db.close() # 关闭连接

    # 测试爬取数据
    # weather_data = fetch_weather_data("北京", city_codes["北京"])
    # print(weather_data)
    # print("解析成功")

    # 测试查询数据更新时间
    # db = connect_db()
    # cursor = db.cursor()
    # # 获取北京城市天气的最新更新的时间日期
    # print(get_latest_update_time(cursor, "北京"))
    # cursor.close()
    # db.close()

    # 测试是否需要更新
    # db = connect_db()
    # cursor = db.cursor()
    # latest_update_time = get_latest_update_time(cursor, "北京")
    # print(f"最新更新时间: {latest_update_time}")
    # print(f"是否需要更新: {should_update_data(latest_update_time)}")
    # cursor.close()
    # db.close()

    # 测试更新数据
    # conn = connect_db()
    # cursor = conn.cursor()
    # data = fetch_weather_data("北京", city_codes.get("北京"))
    # store_weather_data(conn, cursor, "北京", data)
    # logger.info("数据存储完成")

    # 立即执行一次更新
    update_weather_data(force_update=True)

    # 启动定时更新
    # setup_scheduler()
