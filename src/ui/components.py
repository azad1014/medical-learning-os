"""
UI 组件库 — 医学影像学第二大脑

设计系统：
  主色: #1B3A5C (深医疗蓝)
  辅色: #2E86AB (亮蓝)
  强调: #F18F01 (琥珀金)
  
疾病等级色:
  CORE: #2E86AB (蓝)
  SUBTYPE: #A23B72 (紫红)
  PATHOLOGY: #F18F01 (琥珀)
  CATEGORY: #6C757D (灰)
"""

from __future__ import annotations
import streamlit as st


# ══════════════════════════════════════════════
# 全局设计系统 CSS
# ══════════════════════════════════════════════

_CSS_INJECTED = False

def apply_global_css():
    """注入全局设计系统 CSS（幂等，只执行一次）"""
    global _CSS_INJECTED
    if _CSS_INJECTED:
        return
    _CSS_INJECTED = True

    st.markdown("""
    <style>
    /* ── 颜色变量 ── */
    :root {
        --primary: #1B3A5C;
        --primary-light: #2E86AB;
        --primary-dark: #0F2440;
        --secondary: #4A90D9;
        --accent: #F18F01;
        --success: #27AE60;
        --warning: #E67E22;
        --danger: #C0392B;
        --info: #3498DB;
        --bg: #F5F7FA;
        --card-bg: #FFFFFF;
        --border: #E1E8ED;
        --text-primary: #1A2332;
        --text-secondary: #6C757D;
        --text-light: #ADB5BD;
        --tag-core: #2E86AB;
        --tag-subtype: #A23B72;
        --tag-pathology: #F18F01;
        --tag-category: #6C757D;
        --radius-sm: 4px;
        --radius-md: 8px;
        --radius-lg: 12px;
        --shadow-card: 0 1px 3px rgba(0,0,0,0.08);
        --shadow-raised: 0 4px 12px rgba(0,0,0,0.10);
    }

    /* ── 全局 ── */
    html, body, [data-testid="stAppViewContainer"] {
        background-color: var(--bg);
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
        color: var(--text-primary);
    }

    /* ── 侧边栏 ── */
    [data-testid="stSidebar"] {
        background-color: var(--primary-dark);
        border-right: none;
    }
    [data-testid="stSidebar"] .sidebar-content {
        background-color: var(--primary-dark);
    }
    [data-testid="stSidebar"] .stMarkdown, 
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] span {
        color: #E8EDF2;
    }
    [data-testid="stSidebar"] .stRadio label {
        color: #B8C5D6;
        font-size: 0.875rem;
        padding: 6px 12px;
        border-radius: var(--radius-sm);
        transition: all 0.15s ease;
    }
    [data-testid="stSidebar"] .stRadio label:hover {
        background: rgba(255,255,255,0.08);
        color: #FFFFFF;
    }
    [data-testid="stSidebar"] .stRadio [data-testid="baseButton-header"] {
        background: rgba(255,255,255,0.12);
        color: #FFFFFF;
    }
    [data-testid="stSidebar"] hr {
        border-color: rgba(255,255,255,0.10);
        margin: 12px 0;
    }
    [data-testid="stSidebar"] .stCaption {
        color: rgba(255,255,255,0.4);
    }

    /* ── 卡片容器 ── */
    .disease-card {
        background: var(--card-bg);
        border: 1px solid var(--border);
        border-radius: var(--radius-md);
        padding: 16px 20px;
        margin-bottom: 12px;
        box-shadow: var(--shadow-card);
        transition: box-shadow 0.2s ease, border-color 0.2s ease;
    }
    .disease-card:hover {
        box-shadow: var(--shadow-raised);
        border-color: var(--primary-light);
    }
    .disease-card.core {
        border-left: 4px solid var(--tag-core);
    }
    .disease-card.subtype {
        border-left: 4px solid var(--tag-subtype);
    }
    .disease-card.pathology {
        border-left: 4px solid var(--tag-pathology);
    }
    .disease-card.category {
        border-left: 4px solid var(--tag-category);
    }

    /* ── 标签 ── */
    .tag {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 10px;
        font-size: 0.7rem;
        font-weight: 600;
        letter-spacing: 0.3px;
        text-transform: uppercase;
        margin-right: 4px;
    }
    .tag-core    { background: #E8F4F8; color: var(--tag-core); }
    .tag-subtype { background: #F5EAF0; color: var(--tag-subtype); }
    .tag-pathology { background: #FEF3E2; color: var(--tag-pathology); }
    .tag-category  { background: #F0F1F3; color: var(--tag-category); }

    /* ── 系统/器官标签 ── */
    .system-tag {
        display: inline-block;
        padding: 2px 8px;
        border-radius: var(--radius-sm);
        font-size: 0.75rem;
        background: #EEF2F7;
        color: var(--text-secondary);
    }

    /* ── 统计条 ── */
    .stat-bar {
        display: flex;
        gap: 12px;
        margin: 16px 0;
        flex-wrap: wrap;
    }
    .stat-item {
        flex: 1;
        min-width: 100px;
        background: var(--card-bg);
        border: 1px solid var(--border);
        border-radius: var(--radius-md);
        padding: 12px 16px;
        text-align: center;
        box-shadow: var(--shadow-card);
    }
    .stat-value {
        font-size: 1.5rem;
        font-weight: 700;
        color: var(--primary);
        line-height: 1.2;
    }
    .stat-label {
        font-size: 0.75rem;
        color: var(--text-secondary);
        margin-top: 2px;
    }
    .stat-item .stat-icon {
        font-size: 1.2rem;
        margin-bottom: 4px;
    }

    /* ── 全局搜索框 ── */
    .global-search {
        background: var(--card-bg);
        border: 1px solid var(--border);
        border-radius: var(--radius-lg);
        padding: 8px 16px;
        font-size: 0.9375rem;
        width: 100%;
        box-shadow: var(--shadow-card);
        transition: box-shadow 0.2s ease, border-color 0.2s ease;
    }
    .global-search:focus {
        border-color: var(--primary-light);
        box-shadow: 0 0 0 3px rgba(46,134,171,0.15);
        outline: none;
    }

    /* ── 详情面板 ── */
    .detail-section {
        background: var(--card-bg);
        border: 1px solid var(--border);
        border-radius: var(--radius-md);
        padding: 16px 20px;
        margin-bottom: 12px;
    }
    .detail-section h4 {
        font-size: 0.875rem;
        font-weight: 600;
        color: var(--text-secondary);
        margin: 0 0 8px 0;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    .detail-section .content {
        font-size: 0.9375rem;
        line-height: 1.7;
        color: var(--text-primary);
    }

    /* ── 关联资源条 ── */
    .resource-bar {
        display: flex;
        gap: 8px;
        flex-wrap: wrap;
        margin-top: 12px;
    }
    .resource-chip {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        background: #F0F4F8;
        border-radius: 14px;
        padding: 4px 12px;
        font-size: 0.75rem;
        color: var(--text-secondary);
        border: 1px solid var(--border);
    }

    /* ── 导航分组 ── */
    .nav-group-title {
        font-size: 0.65rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 1px;
        color: rgba(255,255,255,0.3);
        padding: 8px 12px 4px;
        margin-top: 8px;
    }

    /* ── 标题区域 ── */
    .page-title {
        font-size: 1.5rem;
        font-weight: 700;
        color: var(--text-primary);
        margin: 0 0 4px 0;
    }
    .page-subtitle {
        font-size: 0.875rem;
        color: var(--text-secondary);
        margin: 0 0 16px 0;
    }

    /* ── 折叠内容 ── */
    .knowledge-toggle {
        cursor: pointer;
        padding: 6px 0;
        font-size: 0.8125rem;
        font-weight: 500;
        color: var(--secondary);
        border-bottom: 1px dashed var(--border);
        margin-bottom: 4px;
    }
    .knowledge-toggle:hover {
        color: var(--primary-light);
    }
    .knowledge-content {
        padding: 8px 0 8px 12px;
        border-left: 2px solid var(--border);
        margin: 4px 0 8px 12px;
        font-size: 0.875rem;
        line-height: 1.6;
    }

    /* ── Button 统一样式 ── */
    .stButton button {
        border-radius: var(--radius-sm) !important;
        font-weight: 500 !important;
        transition: all 0.15s ease !important;
    }
    .stButton button[kind="primary"] {
        background: var(--primary) !important;
        border-color: var(--primary) !important;
    }
    .stButton button[kind="primary"]:hover {
        background: var(--primary-dark) !important;
    }

    /* ── 隐藏 Streamlit 默认品牌 ── */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    [data-testid="stToolbar"] {visibility: hidden;}
    .stAppDeployButton {display: none !important;}

    /* ── 让内容区背景干净 ── */
    .main .block-container {
        padding-top: 1.5rem !important;
        padding-bottom: 1.5rem !important;
    }
    
    /* Sidebar navigation buttons */
    [data-testid="stSidebar"] .stButton button {
        background: transparent !important;
        border: none !important;
        border-radius: 4px !important;
        padding: 6px 12px !important;
        font-size: 0.875rem !important;
        font-weight: 400 !important;
        color: rgba(255,255,255,0.7) !important;
        text-align: left !important;
        transition: all 0.15s ease !important;
    }
    [data-testid="stSidebar"] .stButton button:hover {
        background: rgba(255,255,255,0.08) !important;
        color: #FFFFFF !important;
    }
    [data-testid="stSidebar"] .stButton button:focus:not(:active) {
        background: rgba(46,134,171,0.25) !important;
        color: #FFFFFF !important;
        border-left: 3px solid #2E86AB !important;
    }
    [data-testid="stSidebar"] .stButton {
        margin: 1px 0;
    }
    
    /* Streamlit info/success/warning/error boxes */
    [data-testid="stAlert"] {
        border-radius: 8px;
        border: 1px solid var(--border) !important;
        padding: 8px 16px;
        font-size: 0.875rem;
    }
    .stAlert { border-radius: 8px; border: none; }
    /* Streamlit metrics */
    [data-testid="stMetric"] {
        background: var(--card-bg);
        border: 1px solid var(--border);
        border-radius: 8px;
        padding: 12px 16px;
        box-shadow: var(--shadow-card);
    }
    [data-testid="stMetric"] label {
        font-size: 0.75rem !important;
        color: var(--text-secondary) !important;
    }
    [data-testid="stMetric"] [data-testid="stMetricValue"] {
        font-size: 1.5rem !important;
        font-weight: 700 !important;
        color: var(--primary) !important;
    }
    /* Streamlit tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 0;
        border-bottom: 2px solid var(--border);
        margin-bottom: 16px;
    }
    .stTabs [data-baseweb="tab"] {
        padding: 8px 20px;
        font-size: 0.875rem;
        font-weight: 500;
        color: var(--text-secondary);
        border-bottom: 2px solid transparent;
        margin-bottom: -2px;
        transition: all 0.15s ease;
    }
    .stTabs [data-baseweb="tab"][aria-selected="true"] {
        color: var(--primary);
        border-bottom-color: var(--primary-light);
    }
    .stTabs [data-baseweb="tab"]:hover {
        color: var(--primary);
        background: rgba(46,134,171,0.05);
    }
    /* Streamlit expander */
    .streamlit-expanderHeader {
        font-size: 0.875rem !important;
        font-weight: 600 !important;
        color: var(--text-primary) !important;
        border-radius: 6px !important;
        padding: 8px 12px !important;
    }
    .streamlit-expanderHeader:hover { background: #F0F4F8 !important; }
    [data-testid="stExpander"] {
        border: 1px solid var(--border) !important;
        border-radius: 8px !important;
        margin-bottom: 8px !important;
        background: var(--card-bg) !important;
    }
    /* Streamlit subheader */
    .stSubheader {
        font-size: 1.1rem !important;
        font-weight: 600 !important;
        color: var(--text-primary) !important;
    }
    /* Streamlit text input */
    .stTextInput input {
        border-radius: 8px !important;
        border: 1px solid var(--border) !important;
        font-size: 0.875rem !important;
    }
    .stTextInput input:focus {
        border-color: var(--primary-light) !important;
        box-shadow: 0 0 0 3px rgba(46,134,171,0.15) !important;
    }
    /* Streamlit selectbox */
    .stSelectbox [data-baseweb="select"] > div {
        border-radius: 6px !important;
        border-color: var(--border) !important;
    }
    /* Streamlit progress */
    .stProgress > div > div { background: var(--primary-light) !important; }
    .stProgress > div { background: #E8EDF2 !important; }

    </style>
    """, unsafe_allow_html=True)


# ══════════════════════════════════════════════
# 标签组件
# ══════════════════════════════════════════════

def tag(label: str, level: str = "CATEGORY") -> str:
    """返回等级标签 HTML"""
    level = level.upper().strip()
    cls_map = {
        "CORE": "tag-core",
        "SUBTYPE": "tag-subtype",
        "PATHOLOGY": "tag-pathology",
        "CATEGORY": "tag-category",
        "VALID_CATEGORY": "tag-category",
        "TEXT_FRAGMENT": "tag-category",
    }
    label_map = {
        "CORE": "核心",
        "SUBTYPE": "亚型",
        "PATHOLOGY": "病理",
        "CATEGORY": "泛化",
    }
    cls = cls_map.get(level, "tag-category")
    lbl = label_map.get(level, level)
    return f'<span class="tag {cls}">{lbl}</span>'


def system_organ_tag(system: str, organ: str = "") -> str:
    """返回系统/器官标签 HTML"""
    parts = []
    if system:
        parts.append(f'<span class="system-tag">{system}</span>')
    if organ:
        parts.append(f'<span class="system-tag">{organ}</span>')
    return " → ".join(parts) if parts else ""


# ══════════════════════════════════════════════
# 统计条组件
# ══════════════════════════════════════════════

def stat_bar(items: list[dict]) -> None:
    """items: [{"icon":str, "value":str, "label":str}, ...]"""
    html = '<div class="stat-bar">'
    for it in items:
        html += f"""
        <div class="stat-item">
            <div class="stat-icon">{it.get("icon","")}</div>
            <div class="stat-value">{it["value"]}</div>
            <div class="stat-label">{it["label"]}</div>
        </div>"""
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


# ══════════════════════════════════════════════
# 疾病信息卡片
# ══════════════════════════════════════════════

def disease_card(name: str, level: str = "CATEGORY",
                  system_name: str = "", organ_name: str = "",
                  definition: str = "", chunk_count: int = 0,
                  knowledge: dict | None = None,
                  on_click_key: str = "", key: str = "") -> bool:
    """
    渲染一个疾病卡片。
    返回 True 如果用户点击了"查看详情"按钮。
    """
    level = level.upper().strip() if level else "CATEGORY"
    border_cls = {"CORE":"core","SUBTYPE":"subtype","PATHOLOGY":"pathology"}.get(level, "category")

    html = f'<div class="disease-card {border_cls}">'

    # 标题行：名称 + 等级标签 + 系统/器官
    html += '<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">'
    html += f'<strong style="font-size:1.05rem;color:var(--text-primary);">{name}</strong>'
    html += tag(name, level)  # 使用 name 占位，实际标签在组件外
    html += f'<span style="margin-left:auto;font-size:0.75rem;color:var(--text-light);">Chunk: {chunk_count}</span>'
    html += '</div>'

    # 系统/器官信息
    if system_name or organ_name:
        sys_html = system_organ_tag(system_name, organ_name)
        if sys_html:
            html += f'<div style="margin-bottom:8px;">{sys_html}</div>'

    # 定义摘要
    if definition and definition not in ("None", "文本未提取", "文本未提及", ""):
        truncated = definition[:120] + ("..." if len(definition) > 120 else "")
        html += f'<div style="font-size:0.875rem;color:var(--text-secondary);line-height:1.5;margin-bottom:8px;">{truncated}</div>'

    # 知识字段标签栏
    if knowledge:
        html += '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px;">'
        for field, val in knowledge.items():
            if val and val not in ("None", "文本未提取", "文本未提及", ""):
                short_label = {"definition":"定义","pathology":"病理","ct_findings":"CT","mri_findings":"MRI",
                               "xray_findings":"X线","enhancement_features":"增强","differential_diagnosis":"鉴别",
                               "high_freq_points":"考点"}.get(field, field)
                html += f'<span class="resource-chip" title="{val[:80]}">📄 {short_label}</span>'
        html += '</div>'

    html += '</div>'
    st.markdown(html, unsafe_allow_html=True)

    # 详情按钮（用 st.button 维持交互性）
    if on_click_key:
        return st.button("查看详情 →", key=f"detail_{on_click_key}", use_container_width=False)
    return False


# ══════════════════════════════════════════════
# 详情面板
# ══════════════════════════════════════════════

def detail_section(title: str, content: str | None, empty_msg: str = "暂无内容") -> None:
    """知识字段详情面板"""
    if not content or content in ("None", "文本未提取", "文本未提及", ""):
        return
    st.markdown(
        f'<div class="detail-section">'
        f'<h4>{title}</h4>'
        f'<div class="content">{content}</div>'
        f'</div>',
        unsafe_allow_html=True
    )


# ══════════════════════════════════════════════
# 页面标题
# ══════════════════════════════════════════════

def page_header(title: str, subtitle: str = "") -> None:
    """统一页面标题"""
    st.markdown(f'<h1 class="page-title">{title}</h1>', unsafe_allow_html=True)
    if subtitle:
        st.markdown(f'<p class="page-subtitle">{subtitle}</p>', unsafe_allow_html=True)


# ══════════════════════════════════════════════
# 关联资源条
# ══════════════════════════════════════════════

def resource_bar(items: list[dict]) -> None:
    """
    items: [{"icon":"📄","label":"12 Chunk"}, {"icon":"🃏","label":"3 闪卡"}, ...]
    """
    if not items:
        return
    html = '<div class="resource-bar">'
    for it in items:
        html += f'<span class="resource-chip">{it.get("icon","")} {it["label"]}</span>'
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


# ══════════════════════════════════════════════
# 空状态占位
# ══════════════════════════════════════════════

def empty_state(message: str = "暂无数据", icon: str = "📭") -> None:
    """空状态展示"""
    st.markdown(f"""
    <div style="text-align:center;padding:48px 16px;color:var(--text-light);">
        <div style="font-size:2.5rem;margin-bottom:8px;">{icon}</div>
        <div style="font-size:0.9375rem;">{message}</div>
    </div>
    """, unsafe_allow_html=True)


# ══════════════════════════════════════════════
# 快速操作按钮组
# ══════════════════════════════════════════════

def action_buttons(buttons: list[dict], container_width: bool = True) -> None:
    """
    buttons: [{"label":"生成闪卡","key":"gen","type":"primary"}, ...]
    返回被点击的按钮 key，或 None
    """
    cols = st.columns(len(buttons))
    result = None
    for i, btn in enumerate(buttons):
        with cols[i]:
            if st.button(btn["label"], key=btn.get("key",""), type=btn.get("type","secondary"), use_container_width=container_width):
                result = btn.get("key")
    return result
