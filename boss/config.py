"""配置加载与 BOSS 直聘筛选参数码表。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

# ============ BOSS 直聘 URL 筛选参数码表 ============
# 中文名 -> 地址栏 URL 参数值。更多城市码可在浏览器搜索页地址栏查看。

CITY_MAP = {
    "全国": "100010000",
    "北京": "101010100",
    "上海": "101020100",
    "广州": "101280100",
    "深圳": "101280600",
    "杭州": "101210100",
    "成都": "101270100",
    "武汉": "101200100",
    "西安": "101110100",
    "南京": "101190100",
}

SALARY_MAP = {
    "3K以下": "402",
    "3-5K": "403",
    "5-10K": "404",
    "10-20K": "405",
    "20-50K": "406",
    "50K以上": "407",
}

EXPERIENCE_MAP = {
    "在校生": "108",
    "应届生": "102",
    "经验不限": "101",
    "1年以内": "103",
    "1-3年": "104",
    "3-5年": "105",
    "5-10年": "106",
    "10年以上": "107",
}

DEGREE_MAP = {
    "初中及以下": "209",
    "中专/中技": "208",
    "高中": "206",
    "大专": "202",
    "本科": "203",
    "硕士": "204",
    "博士": "205",
}


@dataclass
class BrowserConfig:
    headless: bool = False
    user_data_dir: str = "user_data"
    channel: str = "chrome"  # 浏览器渠道：chrome=系统Chrome(推荐), chromium=Playwright内置
    mode: str = "cdp"  # cdp=连接已启动的Chrome(推荐,反检测最强), launch=Playwright自行启动
    cdp_port: int = 9222  # CDP 调试端口


@dataclass
class LoginConfig:
    wait_timeout: int = 300
    check_interval: int = 2


@dataclass
class SearchConfig:
    keyword: str = "Python 后端"
    city: str = "全国"
    salary: str = "5-10K"
    experience: str = "1-3年"
    degree: str = "本科"


@dataclass
class ApplyConfig:
    greeting: str = "您好，我对该职位很感兴趣，期待与您进一步沟通。"
    blacklist: list[str] = field(default_factory=list)
    daily_limit: int = 50
    delay_min: int = 5
    delay_max: int = 15


@dataclass
class ReplyConfig:
    poll_interval: int = 180
    salary_expectation: str = "15-20K"
    resume_attachment: str = "resume.pdf"
    templates: dict[str, str] = field(
        default_factory=lambda: {
            "resume": "您好，这是我的简历，请查收。",
            "salary": "我的期望薪资是 {salary}，具体可进一步沟通。",
            "interview": "好的，请问您方便安排什么时间面试？也可以把详细信息发我邮箱。",
            "fallback": "收到，感谢您的关注，我会尽快回复。",
        }
    )
    keywords: dict[str, list[str]] = field(
        default_factory=lambda: {
            "resume": ["简历", "附件", "履历", "发个简历"],
            "salary": ["薪资", "薪酬", "期望", "待遇", "工资"],
            "interview": ["面试", "邀约", "面谈", "约个时间", "方便聊"],
        }
    )


@dataclass
class LLMConfig:
    enabled: bool = False
    base_url: str = "https://api.deepseek.com"
    api_key: str = ""
    model: str = "deepseek-v4-pro"
    timeout: int = 60


@dataclass
class AppConfig:
    browser: BrowserConfig = field(default_factory=BrowserConfig)
    login: LoginConfig = field(default_factory=LoginConfig)
    search: SearchConfig = field(default_factory=SearchConfig)
    apply: ApplyConfig = field(default_factory=ApplyConfig)
    reply: ReplyConfig = field(default_factory=ReplyConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)


def load_config(path: str | Path = "config.yaml") -> AppConfig:
    """从 YAML 文件加载配置，未提供的字段使用默认值。"""
    cfg = AppConfig()
    p = Path(path)
    if p.exists():
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        for section, value in data.items():
            if hasattr(cfg, section) and isinstance(value, dict):
                target = getattr(cfg, section)
                for k, v in value.items():
                    if hasattr(target, k):
                        setattr(target, k, v)
    # API Key 支持从环境变量读取（优先级：配置文件 > 环境变量）
    if not cfg.llm.api_key:
        cfg.llm.api_key = os.environ.get("DEEPSEEK_API_KEY", "")
    return cfg


def load_config(path: str | Path = "config.yaml") -> AppConfig:
    """从 YAML 文件加载配置，未提供的字段使用默认值。"""
    cfg = AppConfig()
    p = Path(path)
    if p.exists():
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        for section, value in data.items():
            if hasattr(cfg, section) and isinstance(value, dict):
                target = getattr(cfg, section)
                for k, v in value.items():
                    if hasattr(target, k):
                        setattr(target, k, v)
    return cfg


def city_code(name: str) -> str:
    return CITY_MAP.get(name, name)


def salary_code(name: str) -> str:
    return SALARY_MAP.get(name, name)


def experience_code(name: str) -> str:
    return EXPERIENCE_MAP.get(name, name)


def degree_code(name: str) -> str:
    return DEGREE_MAP.get(name, name)
