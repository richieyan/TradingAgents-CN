#!/usr/bin/env python3
"""
测试脚本：验证002027的PB数据获取修复
测试基本面快照和分析报告的PB数据是否一致
"""

import sys
import os
import asyncio
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from tradingagents.config.database_manager import get_database_manager
from tradingagents.dataflows.optimized_china_data import OptimizedChinaDataProvider
from tradingagents.dataflows.realtime_metrics import get_pe_pb_with_fallback
import logging

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_fundamentals_api(code: str):
    """测试基本面快照API的PB获取（模拟 /api/stocks/{code}/fundamentals）"""
    logger.info("\n" + "=" * 80)
    logger.info(f"🧪 测试1: 基本面快照API的PB获取 (股票代码: {code})")
    logger.info("=" * 80)
    
    try:
        db_manager = get_database_manager()
        if not db_manager.is_mongodb_available():
            logger.error("❌ MongoDB不可用")
            return None
        
        db = db_manager.get_mongodb_client()['tradingagents']
        code6 = str(code).zfill(6)
        
        # 1. 获取stock_basic_info
        basic_info = db.stock_basic_info.find_one({"code": code6})
        if not basic_info:
            logger.error(f"❌ 未找到股票 {code6} 的基础信息")
            return None
        
        logger.info(f"✅ 找到基础信息: {basic_info.get('name', 'N/A')}")
        logger.info(f"   - PB (stock_basic_info): {basic_info.get('pb', 'N/A')}")
        logger.info(f"   - PB_MRQ (stock_basic_info): {basic_info.get('pb_mrq', 'N/A')}")
        
        # 2. 获取实时PE/PB
        realtime_metrics = get_pe_pb_with_fallback(code6, db.client)
        if realtime_metrics:
            pb_realtime = realtime_metrics.get('pb')
            logger.info(f"✅ 实时PB计算成功: {pb_realtime}")
            logger.info(f"   - 数据来源: {realtime_metrics.get('source', 'N/A')}")
            logger.info(f"   - 是否实时: {realtime_metrics.get('is_realtime', False)}")
        else:
            logger.warning("⚠️ 实时PB计算失败")
            pb_realtime = None
        
        # 3. 模拟API返回逻辑
        pb_final = pb_realtime if pb_realtime else basic_info.get('pb')
        
        logger.info(f"\n📊 最终PB值（模拟API返回）: {pb_final}")
        return pb_final
        
    except Exception as e:
        logger.error(f"❌ 测试失败: {e}", exc_info=True)
        return None


def test_fundamentals_report(code: str):
    """测试分析报告生成时的PB获取"""
    logger.info("\n" + "=" * 80)
    logger.info(f"🧪 测试2: 分析报告生成时的PB获取 (股票代码: {code})")
    logger.info("=" * 80)
    
    try:
        provider = OptimizedChinaDataProvider()
        code6 = str(code).zfill(6)
        
        # 1. 获取股票基础信息
        stock_data = provider._get_stock_basic_info_only(code6)
        logger.info(f"✅ 获取股票基础信息成功")
        logger.info(f"   数据长度: {len(stock_data)} 字符")
        
        # 2. 生成基本面报告（这会调用_estimate_financial_metrics）
        logger.info(f"\n🔧 生成基本面分析报告...")
        report = provider._generate_fundamentals_report(code6, stock_data, "standard")
        
        # 3. 检查报告中的PB值
        logger.info(f"\n📄 检查报告中的PB数据...")
        if "市净率(PB)" in report:
            # 提取PB值
            lines = report.split('\n')
            for line in lines:
                if "市净率(PB)" in line or "市净率 (PB)" in line:
                    logger.info(f"✅ 报告包含PB数据: {line.strip()}")
                    # 检查是否是N/A
                    if "N/A" in line or "数据暂缺" in line or "数据缺失" in line:
                        logger.error(f"❌ PB数据显示为缺失: {line.strip()}")
                        return None
                    else:
                        # 提取数值
                        import re
                        pb_match = re.search(r'(\d+\.?\d*)倍', line)
                        if pb_match:
                            pb_value = float(pb_match.group(1))
                            logger.info(f"✅ 成功提取PB值: {pb_value}")
                            return pb_value
        else:
            logger.error("❌ 报告中未找到PB数据")
            return None
        
        return None
        
    except Exception as e:
        logger.error(f"❌ 测试失败: {e}", exc_info=True)
        return None


def test_parse_mongodb_financial_data(code: str):
    """测试_parse_mongodb_financial_data方法中的PB获取"""
    logger.info("\n" + "=" * 80)
    logger.info(f"🧪 测试3: _parse_mongodb_financial_data中的PB获取 (股票代码: {code})")
    logger.info("=" * 80)
    
    try:
        provider = OptimizedChinaDataProvider()
        code6 = str(code).zfill(6)
        
        # 1. 获取财务数据
        from tradingagents.dataflows.cache.mongodb_cache_adapter import get_mongodb_cache_adapter
        adapter = get_mongodb_cache_adapter()
        financial_data = adapter.get_financial_data(code6)
        
        if not financial_data:
            logger.error(f"❌ 未找到股票 {code6} 的财务数据")
            return None
        
        logger.info(f"✅ 找到财务数据")
        logger.info(f"   包含字段: {list(financial_data.keys())[:10]}...")
        
        # 2. 调用_parse_mongodb_financial_data
        logger.info(f"\n🔧 解析财务数据...")
        metrics = provider._parse_mongodb_financial_data(financial_data, 10.0)  # 使用默认价格
        
        if not metrics:
            logger.error("❌ 财务数据解析失败")
            return None
        
        # 3. 检查PB值
        pb_value = metrics.get('pb', 'N/A')
        logger.info(f"\n📊 解析结果中的PB值: {pb_value}")
        
        if pb_value == "N/A":
            logger.error("❌ PB值为N/A，说明获取失败")
            return None
        else:
            # 提取数值
            import re
            pb_match = re.search(r'(\d+\.?\d*)倍', str(pb_value))
            if pb_match:
                pb_float = float(pb_match.group(1))
                logger.info(f"✅ 成功提取PB值: {pb_float}")
                return pb_float
        
        return None
        
    except Exception as e:
        logger.error(f"❌ 测试失败: {e}", exc_info=True)
        return None


def main():
    """主测试函数"""
    code = "002027"
    logger.info(f"\n{'='*80}")
    logger.info(f"🚀 开始验证PB数据获取修复 (股票代码: {code})")
    logger.info(f"{'='*80}\n")
    
    results = {}
    
    # 测试1: 基本面快照API
    pb_api = test_fundamentals_api(code)
    results['api'] = pb_api
    
    # 测试2: 分析报告生成
    pb_report = test_fundamentals_report(code)
    results['report'] = pb_report
    
    # 测试3: _parse_mongodb_financial_data
    pb_parse = test_parse_mongodb_financial_data(code)
    results['parse'] = pb_parse
    
    # 汇总结果
    logger.info("\n" + "=" * 80)
    logger.info("📋 测试结果汇总")
    logger.info("=" * 80)
    logger.info(f"1. 基本面快照API PB值: {pb_api}")
    logger.info(f"2. 分析报告生成 PB值: {pb_report}")
    logger.info(f"3. 财务数据解析 PB值: {pb_parse}")
    
    # 验证一致性
    logger.info("\n" + "=" * 80)
    logger.info("✅ 验证结果")
    logger.info("=" * 80)
    
    if pb_api and pb_report:
        if abs(pb_api - pb_report) < 0.01:
            logger.info(f"✅ 通过: 基本面快照和分析报告的PB值一致 ({pb_api} ≈ {pb_report})")
        else:
            logger.warning(f"⚠️ 警告: 基本面快照和分析报告的PB值不一致 ({pb_api} ≠ {pb_report})")
    
    if pb_parse:
        logger.info(f"✅ 通过: 财务数据解析成功获取PB值 ({pb_parse})")
    else:
        logger.error(f"❌ 失败: 财务数据解析未获取到PB值")
    
    if pb_report and pb_report != "N/A":
        logger.info(f"✅ 通过: 分析报告成功包含PB数据 ({pb_report})")
    else:
        logger.error(f"❌ 失败: 分析报告未包含PB数据或显示为N/A")
    
    logger.info("\n" + "=" * 80)
    logger.info("🎯 测试完成")
    logger.info("=" * 80)


if __name__ == "__main__":
    main()

