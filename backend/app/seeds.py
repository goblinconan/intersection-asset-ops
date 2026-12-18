"""基础字典数据写入入口（B1 实现网络域、区域、设备类型与系统参数）。"""

import logging

logger = logging.getLogger("app.seeds")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logger.info("基础字典数据将在 B1 批次随数据模型一并提供，当前无操作。")


if __name__ == "__main__":
    main()
