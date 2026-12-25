import os

# 项目根目录
# __file__ 是 Python 的一个内置变量，表示当前脚本文件的路径。
# os.path.abspath() 的作用：把相对路径转成绝对路径。
# os.path.dirname() 的作用：去掉路径的最后一段（文件名），保留目录部分。
# os.path.join() 的作用：把多段路径拼起来
# abspath获取绝对路径，dirname转为路径名格式，join添加新的目录
# .. 在路径语义中表示上一级目录
# 获取当前文件所在目录(..\Smart_Voyage)的上一级目录(..\Project)，也就是“项目根目录”的路径
# project_root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
# D:\Code\HeiMa\Python\PythonDemo\Project\Smart_Voyage\..
# 等价于 D:\Code\HeiMa\Python\PythonDemo\Project\
# print(project_root)

# 这是更推荐的写法
# os.path.abspath() 的作用：把相对路径转成绝对路径。
# os.path.dirname() 的作用：去掉路径的最后一段（文件名），保留目录部分。也可以直观理解为返回上一级目录
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# print(project_root)

# 定义配置文件
class Config:
    def __init__(self):
        # 大模型配置
        self.base_url = "http://localhost:11434/v1"
        self.api_key = "sk-ollama"
        self.model_name = "qwen3:8b"

        # 数据库配置
        self.host = "localhost"
        self.user = "root"
        self.password = "2003SYL12y23r"
        self.database = "travel_rag"

        # 日志配置
        self.log_file = os.path.join(project_root, "Smart_Voyage", "logs", "app.log")

if __name__ == '__main__':
    config = Config()
    print(config.log_file)
