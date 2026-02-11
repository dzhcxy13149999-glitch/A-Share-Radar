import os
import urllib.request
import requests
import streamlit as st
import akshare as ak
import pandas as pd
import matplotlib.pyplot as plt
from wordcloud import WordCloud
import platform
from datetime import datetime
import glob
# 🌟 终极防线：彻底绕过 Mac 底层代理和环境变量干扰
urllib.request.getproxies = lambda: {}
os.environ['no_proxy'] = '*' 

# --- 页面基本设置 ---
st.set_page_config(page_title="A股热点选股助手", page_icon="📈", layout="wide")
st.title("🔥 A股全市场热点风向标 (离线防封版)")

# --- 辅助函数 ---
def get_font_path():
    # 直接读取与 text.py 同一目录（桌面）下的字体文件
    return "msyh.ttf"  # 如果你下载的是其他名字，比如 msyh.ttf，就改成对应的名字

FONT_PATH = get_font_path()

def generate_ai_strategy(all_sectors_df, continuous_sectors):
    """基于量化规则的 AI 盘面诊断引擎"""
    if all_sectors_df.empty:
        return "数据获取异常，AI无法生成诊断。"
        
    # 1. 测算市场情绪温度计（赚钱效应）
    up_count = len(all_sectors_df[all_sectors_df['涨跌幅'] > 0])
    total_count = len(all_sectors_df)
    up_ratio = up_count / total_count if total_count > 0 else 0

    advice = []
    advice.append(f"**🌡️ 市场整体温度：** 当前上涨板块比例约为 **{up_ratio:.0%}**。")

    if up_ratio > 0.6:
        advice.append("📈 **情绪定性：** 市场整体**赚钱效应良好**，做多情绪高涨，容错率较高。")
        market_state = "good"
    elif up_ratio < 0.3:
        advice.append("📉 **情绪定性：** 市场整体**亏钱效应明显**，处于退潮期或冰点期，极易被套。")
        market_state = "bad"
    else:
        advice.append("🌊 **情绪定性：** 市场处于**震荡分化期**，板块之间互相抽血。")
        market_state = "normal"

    # 2. 结合主线生成终极操作建议
    advice.append("\n**💡 AI 交易策略生成：**")
    if continuous_sectors:
        advice.append(f"资金进攻方向明确，**【{', '.join(continuous_sectors[:3])}】**等板块具备持续性。")
        if market_state == "good":
            advice.append("👉 **执行动作：积极做多！** 围绕主线板块的「核心龙头股」逢低吸纳或右侧打板，坚决不要在没有热度边缘股上浪费仓位。")
        else:
            advice.append("👉 **执行动作：抱团取暖。** 市场整体虽然弱，但资金都在向这几个核心板块避险。适合轻仓试错前排抗跌龙头，严设 5% 止损线。")
    else:
        advice.append("今日 Top 榜单较昨日大换血，**缺乏清晰的持续性主线**。")
        if market_state == "bad":
            advice.append("👉 **执行动作：强烈建议空仓或极轻仓观望！** 这是典型的「电风扇」割韭菜行情，多做多错，管住手就是最大的赚钱。")
        else:
            advice.append("👉 **执行动作：潜伏打法。** 市场没有绝对主线，不适合追高打板。昨天涨的今天大概率跌，切忌追涨杀跌，只适合寻找低位板块潜伏。")

    # 免责声明
    advice.append("\n*⚠️ 免责声明：以上为基于量化指标生成的模拟 AI 诊断，A股变幻莫测，据此交易风险自担。*")

    return "\n".join(advice)

def is_limit_up(stock_code, pct_change):
    """动态判断是否达到涨停阈值"""
    code_str = str(stock_code)
    if code_str.startswith(('688', '300')):
        return pct_change >= 19.5
    elif code_str.startswith(('8', '4', '9')):
        return pct_change >= 29.5
    else:
        return pct_change >= 9.5

# --- 🚀 核心逻辑：带本地备份的数据获取 ---
@st.cache_data(ttl=300)
def get_hot_sectors_data():
    """获取板块数据：带每日历史快照功能"""
    # 获取今天的日期，格式如 "2023-10-25"
    today_str = datetime.now().strftime("%Y-%m-%d")
    daily_file_path = f"hot_sectors_{today_str}.csv"
    
    try:
        df = ak.stock_board_concept_name_em()
        df = df[['板块名称', '板块代码', '最新价', '涨跌幅', '总市值', '换手率']]
        df['涨跌幅'] = pd.to_numeric(df['涨跌幅'], errors='coerce')
        df = df.dropna(subset=['涨跌幅'])
        
        # 每天都存一份以日期命名的快照，这就是我们的私人数据库！
        df.to_csv(daily_file_path, index=False, encoding='utf-8-sig')
        return df
        
    except Exception as e:
        # 抓取失败时，读取最新的本地快照救急
        history_files = sorted(glob.glob("hot_sectors_*.csv"), reverse=True)
        if history_files:
            latest_file = history_files[0]
            st.warning(f"⚠️ 实时接口受限，正在使用最新离线数据: {latest_file}")
            return pd.read_csv(latest_file)
        else:
            st.error("无法获取数据且无本地备份。")
            return pd.DataFrame()
        
def get_continuous_main_lines(curr_top_df, top_n):
    """自动对比找主线：今天的前N名 和 上一个交易日的前N名 取交集"""
    today_str = datetime.now().strftime("%Y-%m-%d")
    # 查找本地所有历史快照文件
    history_files = sorted(glob.glob("hot_sectors_*.csv"), reverse=True)
    
    prev_file = None
    # 寻找距离今天最近的“前一个交易日”的快照
    for f in history_files:
        if today_str not in f:  # 只要不是今天的文件就行
            prev_file = f
            break
            
    if prev_file:
        try:
            prev_df = pd.read_csv(prev_file)
            # 获取上一个交易日的前N名板块名称
            prev_top = prev_df.sort_values(by='涨跌幅', ascending=False).head(top_n)['板块名称'].tolist()
            # 获取今天的前N名板块名称
            curr_top = curr_top_df['板块名称'].tolist()
            
            # 划重点：利用 Python 的集合(set)求交集，这就是真主线！
            continuous_sectors = list(set(curr_top) & set(prev_top))
            return continuous_sectors, prev_file
        except:
            return [], None
            
    return [], None  # 如果没有昨天的文件，返回空

@st.cache_data(ttl=60)
def get_sector_cons(sector_name):
    """获取成分股数据：为每个板块建立独立的本地缓存文件"""
    # 将板块名称处理为合法的文件名
    safe_name = "".join(x for x in sector_name if x.isalnum())
    file_path = f"cons_backup_{safe_name}.csv"
    
    try:
        # 1. 尝试在线抓取
        df = ak.stock_board_concept_cons_em(symbol=sector_name)
        df = df[['代码', '名称', '最新价', '涨跌幅', '成交量', '换手率']]
        df['涨跌幅'] = pd.to_numeric(df['涨跌幅'], errors='coerce')
        df = df.sort_values(by='涨跌幅', ascending=False)
        
        # 2. 抓取成功，按板块名称保存备份
        df.to_csv(file_path, index=False, encoding='utf-8-sig')
        return df
        
    except Exception as e:
        # 3. 抓取失败，读取对应板块的本地备份
        if os.path.exists(file_path):
            st.warning(f"⚠️ 无法实时获取【{sector_name}】成分股，已切换为本地离线备份数据。")
            return pd.read_csv(file_path)
        else:
            raise Exception(f"接口受限且无本地缓存。")

# --- 侧边栏 ---
st.sidebar.header("🕹️ 控制台")
show_wordcloud = st.sidebar.checkbox("显示热点词云", value=True)
top_n = st.sidebar.slider("左侧/右侧 显示榜单数量", 5, 30, 10)

# --- 主界面布局 ---
with st.spinner('📡 正在扫描全市场资金流向...'):
    all_sectors = get_hot_sectors_data()

if not all_sectors.empty:
    col1, col2 = st.columns([1, 1])

    # --- 左侧：热点词云图 ---
    with col1:
        st.subheader("☁️ 今日市场情绪云")
        if show_wordcloud:
            hot_data = all_sectors[all_sectors['涨跌幅'] > 0]
            if not hot_data.empty:
                data_dict = dict(zip(hot_data['板块名称'], hot_data['涨跌幅']))
                try:
                    wc = WordCloud(
                        font_path=FONT_PATH,  
                        width=800, 
                        height=500, 
                        background_color='white',
                        colormap='Reds',      
                        max_words=80,         
                        relative_scaling=0.5  
                    ).generate_from_frequencies(data_dict)

                    fig, ax = plt.subplots(figsize=(10, 6))
                    ax.imshow(wc, interpolation='bilinear')
                    ax.axis('off') 
                    st.pyplot(fig)
                except Exception as e:
                    st.error("词云生成失败，请检查字体路径。")
            else:
                st.info("今日市场情绪低迷，无明显上涨板块。")

    # --- 右侧：涨幅排行榜 ---
    # --- 右侧：涨幅排行榜 ---
    with col2:
        st.subheader(f"🏆 领涨板块 Top {top_n}")
        top_sectors = all_sectors.sort_values(by='涨跌幅', ascending=False).head(top_n)
        st.dataframe(top_sectors[['板块名称', '涨跌幅', '换手率', '最新价']], use_container_width=True, hide_index=True)

        # ✨ 新增：核心主线识别雷达
        st.markdown("---")
        st.subheader("🎯 核心主线识别 (连榜测试)")
        continuous_sectors, prev_file = get_continuous_main_lines(top_sectors, top_n)
        
        if prev_file:
            if continuous_sectors:
                st.success(f"🔥 **真主线确认！** 以下板块连续登榜：\n\n **{', '.join(continuous_sectors)}**")
                st.caption(f"对比数据源: 昨日快照 ({prev_file})")
            else:
                st.warning("🧊 **电风扇行情预警！** 今日Top榜单与昨日完全不同，资金毫无留恋，建议空仓或极轻仓观望！")
        else:
            st.info("🕒 **AI雷达正在记忆...** 由于今天是您第一天运行此功能，系统已为您拍下今日快照。**明天再次运行，即可解锁主线对比功能！**")
# === 将这段代码放在刚才写的主线识别 (continuous_sectors) 获取之后 ===
    # 假设你已经获取了 continuous_sectors，如果没有历史文件，它可能是空列表 []

    st.markdown("---")
    st.subheader("🤖 AI 盘面智能诊断")
    
    # 调用我们刚刚写的 AI 分析函数
    ai_analysis_text = generate_ai_strategy(all_sectors, continuous_sectors)
    
    # 用 info 框高亮显示 AI 的结论
    st.info(ai_analysis_text)
    # --- 下方：个股深度挖掘 ---
    st.markdown("---")
    st.subheader("🔍 深度挖掘：龙虎榜与涨停急先锋")
    target_sector = st.selectbox("🎯 选择热门板块查看资金打法：", top_sectors['板块名称'].tolist(), index=0)

    if target_sector:
        with st.spinner(f"正在拆解【{target_sector}】成分股..."):
            try:
                stock_df = get_sector_cons(target_sector)
                limit_up_list = [row for _, row in stock_df.iterrows() if is_limit_up(row['代码'], row['涨跌幅'])]
                limit_up_df = pd.DataFrame(limit_up_list)

                c1, c2 = st.columns([2, 1])
                with c1:
                    st.write(f"📊 **{target_sector}** - 个股排行")
                    st.dataframe(stock_df.head(15), use_container_width=True, hide_index=True)
                
                with c2:
                    st.write("🚀 **日内龙头**")
                    if not limit_up_df.empty:
                        for _, row in limit_up_df.iterrows():
                            board_tag = "20CM" if str(row['代码']).startswith(('688', '300')) else "30CM" if str(row['代码']).startswith(('8', '4', '9')) else "主板"
                            st.error(f"[{board_tag}] {row['名称']} (+{row['涨跌幅']}%)") 
                    else:
                        st.info("💧 暂无强势涨停股")

            except Exception as e:
                st.warning(f"该板块数据获取失败: {e}")

# ==========================================
    # 👇👇👇 把“主力资金透视镜”代码贴在这里 👇👇👇
    # 注意缩进：和上面的 if target_sector: 保持对齐（前面退格到只有4个空格）
    # ==========================================
    st.markdown("---")
    st.subheader("🕵️‍♂️ 主力资金透视镜 (洞察砸盘 / 洗盘)")

    # 确保刚才获取板块成分股成功了才执行
    if 'stock_df' in locals() and not stock_df.empty:
        # 分两列排版
        f_col1, f_col2 = st.columns([1, 2])
        
        with f_col1:
            st.write("请从上方板块中选择一只个股进行透视：")
            # 把股票名称和代码拼起来，做成下拉选项
            stock_options = [f"{row['名称']} ({row['代码']})" for _, row in stock_df.iterrows()]
            selected_stock_str = st.selectbox("🎯 锁定目标个股：", stock_options, index=0)
            
            # 提取出干净的股票代码和名称
            target_stock_code = selected_stock_str.split("(")[1].replace(")", "")
            target_stock_name = selected_stock_str.split(" (")[0]
            
        with st.spinner(f"正在追踪【{target_stock_name}】的主力资金动向..."):
            try:
                # 判断是沪市、深市还是北交所，动态分配市场后缀
                market_suffix = "sh" if target_stock_code.startswith('6') else ("bj" if target_stock_code.startswith(('8','4','9')) else "sz")
                
                # 获取个股资金流向历史数据 (东财接口)
                fund_df = ak.stock_individual_fund_flow(stock=target_stock_code, market=market_suffix)
                
                # 截取最近 10 个交易日的数据用来分析
                recent_fund = fund_df.tail(10).copy()
                
                # 东财的数据是绝对值元，除以一万变成“万元”，看起来更直观
                recent_fund['主力净流入(万元)'] = pd.to_numeric(recent_fund['主力净流入-净额'], errors='coerce') / 10000
                recent_fund['涨跌幅'] = pd.to_numeric(recent_fund['涨跌幅'], errors='coerce')
                
                with f_col2:
                    st.write(f"📊 **{target_stock_name} - 近10日主力净流入(万元)**")
                    # 使用 Streamlit 自带的柱状图，0轴以上是流入，0轴以下是流出
                    st.bar_chart(recent_fund.set_index('日期')['主力净流入(万元)'])
                    
                # --- AI 资金逻辑推演 (寻找量价背离) ---
                st.write("🤖 **AI 主力意图推演：**")
                
                # 抓取最近 3 天的资金总和与价格总涨幅
                last_3_days_fund = recent_fund['主力净流入(万元)'].tail(3).sum()
                last_3_days_price = recent_fund['涨跌幅'].tail(3).sum()
                
                if last_3_days_fund > 0 and last_3_days_price < 0:
                    st.success("🕵️ **疑似洗盘 (偷偷进场)：** 近3日股价整体下跌，但主力资金呈现净流入。主力大概率在借势打压吸筹，可加入自选股重点观察低吸机会！")
                elif last_3_days_fund < 0 and last_3_days_price > 0:
                    st.error("⚠️ **疑似拉高出货 (砸盘跑路)：** 近3日股价整体上涨，但主力资金却在暗中净流出（撤退）。表面繁荣，散户在接盘，切忌追高！")
                elif last_3_days_fund > 0 and last_3_days_price > 0:
                    st.info("🚀 **量价齐升 (资金合力)：** 股价和主力资金同步向上，资金攻击意愿强烈，行情健康，适合顺势持有。")
                else:
                    st.warning("📉 **资金溃退 (主跌浪)：** 股价下跌且主力资金大幅净流出，主力没有护盘意愿，处于阴跌或退潮期，建议规避。")

            except Exception as e:
                st.warning(f"无法获取该股资金流向数据（可能是刚上市的新股或网络暂时受限）。报错: {e}")
    # ==========================================
    # 👆👆👆 插入结束 👆👆👆

else:
    st.error("❌ 无法获取数据：实时网络受限，且您的电脑中尚未生成本地备份文件。")

