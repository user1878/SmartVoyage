import datetime
import json
from datetime import timedelta, datetime, date
from decimal import Decimal


# 定义编码器方法，用于格式化单个对象
def default_encoder(obj):
    # 检查是否为datetime，返回带时间的格式化字符串
    if isinstance(obj, datetime):
        return obj.strftime('%Y-%m-%d %H:%M:%S')
    # 检查是否为date，返回日期格式化字符串
    if isinstance(obj, date):
        return obj.strftime('%Y-%m-%d')
    # 检查是否为timedelta，转换为字符串
    if isinstance(obj, timedelta):
        return str(obj)
    # 检查是否为Decimal，转换为浮点数
    if isinstance(obj, Decimal):
        return float(obj)
    # 上述情况都不符合，返回原对象
    return obj

# 定义自定义JSON编码器类，继承自json.JSONEncoder，用于处理非标准类型序列化
class DateEncoder(json.JSONEncoder):
    def default(self, obj):
        # 检查是否为datetime，返回带时间的格式化字符串
        if isinstance(obj, datetime):
            return obj.strftime('%Y-%m-%d %H:%M:%S')
        # 检查是否为date，返回日期格式化字符串
        if isinstance(obj, date):
            return obj.strftime('%Y-%m-%d')
        # 检查是否为timedelta，转换为字符串
        if isinstance(obj, timedelta):
            return str(obj)
        # 检查是否为Decimal，转换为浮点数
        if isinstance(obj, Decimal):
            return float(obj)
        # 上述情况都不符合，调用父类默认方法
        return super().default(obj)

if __name__ == '__main__':
    print(default_encoder(datetime(2025, 8, 11, 8, 0)))
    print(default_encoder(date(2025, 8, 11)))
    print(default_encoder(timedelta(days=1)))
    print(default_encoder(Decimal('123.45')))
    print('*' * 80)

    encoder = DateEncoder()
    print(encoder.default(datetime(2025, 8, 11, 8, 0)))
    print(encoder.default(date(2025, 8, 11)))
    print(encoder.default(timedelta(days=1)))
    print(encoder.default(Decimal('123.45')))