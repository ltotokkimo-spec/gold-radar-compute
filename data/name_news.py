"""個股新聞「同名過濾」：股名是常用詞時（至上、合一、統一…），Google 新聞會混進無關新聞。
規則由 App 庫 stock-app/src/engine/nameNews.ts 搬過來（只看標題文字、不用 AI），App 改規則時要同步改這裡。
1. 標題裡的名稱其實是另一檔更長的股名（長榮→長榮航）不算；2. 常用詞股名：名稱左右要斷得開，且要有股市字眼；
3. 和更有名的公司同名：只收寫了代號或公司全名的。名稱旁邊直接寫代號的一律算。"""
import re
COMMON = set("""三商 三聯 三能 三豐 上品 世紀 中台 中天 中工 中環 中福 中航 中華 中視 中連 中電 互動 五福 亞信 亞泰 亞通 亞都 京城 信實 信立 信義 倍力 傳奇 元山 光明 光環 光罩 全國 全域 全家 全新 公準 六福 六角 典範 再生 冠軍 冠星 凱美 創意  力士 力山 力成 加高 動力 勝品 勝德 南亞 南光 南六 南港 南僑 卓越 博大 原相 及成 台南 合一 和成 地球 國產 國賓 夏都 大中 大同 大地 大宇 大將 大山 大東 大樹 大江 大洋 大田 大甲 大立 大華 大量 天仁 天宇 天良 太子 太景 太極  奇偶 好德 如興 安力 安可 安國 安心 安格 宏亞 宏偉 宏和 宏盛 宏觀 宏泰 宣德 富林 富田 寒舍 尚茂 居易 展宇 山富 工信 巨大 幸福 廣宇 廣明 廣豐 建國 建大 建達 得力 德勝 德昌 必應 志強 愛普 慧智 懷特 振發 捷敏 數字 新代 新建 新海  新漢 新產 新興 新門 新麗 日友 日成 明安 明泰 易威 星通 星雲 春源 春雨 景岳 智基 智通 有益 李洲 材料 東元 東和 東明 東森 東華 東陽 松和 松崗 森田 榮昌 榮星 樂意 橘子 橙的 櫻花 欣欣 正基 正德 正道 氣立 永信 永光 永固 永新 永道  泰合 泰山 泰福 泰茂 泰豐 海光 海灣 海華 港建 滿心 漢平 漢康 濟生 無敵 熱映 特力 王座 環宇 環球 瑞智 生合 生展 生達 百一 百容 百德 百達 益安 直得 神盾 福壽 福興 福華 福裕 秋雨 立德 立誠 精元 精技 精材 精確 精英 精華 精誠 紅木  統一 統領 綠意 綠河 綠茵 網龍 美時 美食 群光 聯亞 聯合 聯強 聯德 聯成 聯華 能率 至上 興農 茂林 華園 華夏 華安 華廣 華新 華東 華立 華義 華興 藍天 虎山 蒙恬 豐興 辣椒 進階 達明 達能 遠見 鄉林 金寶 金橋 金洲 金雨 長盛 長興 長虹  關中 陸海 陽明 雄獅 雙喜 雙美 雙鍵 霹靂 青雲 順天 順德 順發 順達 高力 高林 鳳凰 黑松 鼎天""".split())
FOREIGN = {
    '三星': re.compile(r"三星科技"),
    '世界': re.compile(r"世界先進"),
    '佳能': re.compile(r"佳能企業"),
    '花王': None,
    '惠普': re.compile(r"惠普電"),
    '強生': re.compile(r"強生化學|強生製藥"),
    '恆大': re.compile(r"恆大公司|台灣恆大"),
    '新華': re.compile(r"新華泰富"),
    '達能': re.compile(r"達能科技"),
    '遠見': re.compile(r"遠見科技"),
}
ALIAS = {
    '中華': re.compile(r"中華車|中華汽車"),
    '統一': re.compile(r"統一企業|統一企(?!圖)"),
    '國產': re.compile(r"國產建材|國產實業"),
    '大同': re.compile(r"大同公司"),
    '台南': re.compile(r"台南企業"),
    '中天': re.compile(r"中天生技"),
    '信義': re.compile(r"信義房屋"),
    '高力': re.compile(r"高力熱處理"),
    '陽明': re.compile(r"陽明海運"),
    '巨大': re.compile(r"巨大集團|巨大機械"),
    '全家': re.compile(r"全家便利"),
    '櫻花': re.compile(r"台灣櫻花"),
    '數字': re.compile(r"數字科技"),
    '創意': re.compile(r"創意電子"),
    '泰山': re.compile(r"泰山企業"),
    '南亞': re.compile(r"南亞塑膠"),
}
NOT_THIS = {
    '合一': re.compile(r"[九三二四五多幾價]合一|房地合一|合一(?:稅|選|公投)|(?:藍白|政黨)合一"),
    '統一': re.compile(r"統一(?:獅|超|證|投信|投顧|實|編|規|採|標|管|發票|FANG|美|恒|ESG|前|升級|高息|台股|台灣|全球|千里馬|戰| ?e ?起發)|主動統一|(?:兩岸|和平|談|反)統一|統一\s*\d+[A-Z]?"),
    '中華': re.compile(r"中華(?:隊|民國|民族|文化|台北|電|職|男|女|航|郵|健|黑|美食|經濟|路|票|化|食|資安|開發|信用|大學|投信|人民|奧|足|籃|棒)"),
    '國產': re.compile(r"國產(?:車|化|新|疫|藥|AI|晶片|手機|電影|片|遊|飛|潛|軍|無人|豬|牛|水|品|替|大|汽|半導體|GPU|模型|軟|設|機|電子|電動|生醫)|國產署|財政部國產"),
    '陽明': re.compile(r"王陽明|陽明(?:山|交|醫|大學|春天|海洋|院區|教養|市政|國|書)|南市陽明|國立陽明"),
    '南亞': re.compile(r"南亞(?:科|洲|國|地區|熱帶|季|各|市場)|東南亞"),
    '新產': re.compile(r"新產(?:品|業|線|能|製|地|房|婦|權|機|生|出)"),
    '巨大': re.compile(r"巨大(?:的|影|壓|衝擊|商機|市場|潛|變|挑|風|差|損|成|利益|貢|魅|力|需求|爭|漲|跌|訂單)|(?:更|最|極|超級?)巨大"),
    '長榮': re.compile(r"李長榮|長榮(?:大學|大勝|家具|中學|女中|高中|百合|桂冠|航)"),
    '晶華': re.compile(r"晶華微|ST ?晶華|晶華(?:國際)?酒店(?:舉|辦|登)"),
    '是方': re.compile(r"是方(?:法|便|向|案|式|面|濟|舟|形|程|寸)"),
    '佳大': re.compile(r"[最絕更]佳大|佳大(?:爆發|獎|作|戲)"),
    '大成': re.compile(r"大成(?:報|銀河|鋼|玉米|長|功|就|本|熟|效|癮|焦點)|(?:集|擴|最|[一二三四五]|強|拿|老|加拿|ETF)大?大成|ETF大成"),
    '東台': re.compile(r"東台(?:灣|南|中|北|語)|[花屏]東台"),
    '大立': re.compile(r"大立(?:光|委|法|場|功|百貨)|[重莊偉]大立"),
    '聯華': re.compile(r"聯華(?:電子|超市|林德|食|氣體|神通)"),
    '國建': re.compile(r"[中美韓英泰法德各全該]國建|國建(?:廠|造|設|築|交|立|議|會|署|置|構|案|軍)"),
    '百和': re.compile(r"[上下\d]百和"),
    '遠傳': re.compile(r"[永久]遠傳"),
    '榮成': re.compile(r"榮成(?:市|石島)"),
    '立端': re.compile(r"(?:獨|國|建|中|對)立端"),
}
FIN = re.compile(r"股(?!份有限公司)|營收|法說|EPS|獲利|財報|虧損|轉盈|盈餘|淨利|毛利|目標價|外資|投信|法人|自營商|買超|賣超|漲|跌停|重挫|走高|走低|權證|除息|配息|殖利率|概念|供應鏈|董事|董座|總經理|法人說明會|處置|注意交易|公告|億元|訂單|出貨|產能|擴產|Q[1-4]|[一二三四1-4]季|月營|年增|月增|季增|年減|月減|熱門權|貨櫃|運價|航線|歐洲線|歐美線|機台|工具機|設備|新廠|個股|族群|題材|ETF|成分", re.I)
FIN_SRC = re.compile(r"鉅亨|MoneyDJ|股|財經|經濟日報|工商|CMoney|Genet|財訊|理財|財報|優分析|富聯網|聚財|證券")
LEFT = re.compile(r"(?:公司|集團|買超|賣超|加碼|減碼|買進|賣出|調節|外資|投信|法人|看好|點名|大廠|龍頭|廠|商|業者|族群|概念股|個股|股|股王|股后|上市|上櫃|興櫃|包括|包含|以及|如|與|和|及|由|對|攜手|聯手|入股|併購|收購|轉投資|旗下|子公司|母公司|挑戰|台灣|台股|焦點|熱門|標的|飯店|藥廠|航運|貨櫃三雄|時報|新增|刪除|納入)$")
RIGHT = re.compile(r"^(?:公司|集團|控股|投控|企業|實業|科技|工業|電子|生技|生醫|藥|海運|建設|營造|金控|法說|法人說明會|營收|獲利|財報|股價|股票|股東|股|個股|董|總經理|總座|執行長|財務長|發言人|處長|員工|工會|去年|今年|明年|本季|上季|下季|上半年|下半年|前[\d一二三四]|第[一二三四]季|FY\d|Q\d|\d|[一二三四五六七八九十]+月|單月|單季|累計|每股|EPS|權證|除息|配息|配發|現金|受邀|受惠|召開|公告|宣布|澄清|獲|拿下|奪|接單|訂單|擴|投資|砸|斥資|買|賣|出貨|產能|毛利|目標價|外資|投信|漲|跌|攻|衝|飆|勁揚|走|重挫|亮燈|鎖|爆|創|登|站上|跌破|失守|轉|虧|賺|由|營運|業績|旺|看好|看旺|看淡|樂觀|保守|估|預估|預期|料|力拚|拚|攜手|聯手|與|和|及|等|也|將|再|續|連|躍|成為|推出|新|首|在|從|揭|曝|談|喊|回應|強調|表示|指出|稱|旗下|子公司|今|明|昨|早盤|盤中|盤後|開盤|收盤|列|遭|被|入列|入選|納入|自結|鞏固|布局|佈局|跨足|啟動|打造|最大|分割|挑戰|搶攻|切入|\(|（)")
CJK = re.compile(r"[\u3400-\u9fffA-Za-z0-9]")


def bare(n):
    """去掉 -KY、*、-創 這些掛牌記號"""
    return re.sub(r"(?:-KY|-DR|-創|\*)+$", "", n).strip()


def has_code(text, name, code):
    n, c = re.escape(bare(name)), re.escape(code)
    return bool(re.search(rf"{n}(?:-KY|\*|-創)?[\s(（\[【〔<-]*{c}(?!\d)|(?<!\d){c}(?:-?TWO?|\.TWO?)?[\s)）\]】:：-]*{n}", text, re.I)
                or re.search(rf"[(（<]{c}(?:[-.]TWO?)?[)）>]", text, re.I))


def mentions(text, name, code, longer=(), source=""):
    """這個標題是不是真的在講這檔股票"""
    n = bare(name)
    if not n or not text: return False
    if has_code(text, name, code) or (name != n and name in text): return True
    if n in FOREIGN: return bool(FOREIGN[n] and FOREIGN[n].search(text))
    if n in ALIAS and ALIAS[n].search(text): return True
    if n in NOT_THIS: text = NOT_THIS[n].sub(lambda m: "\u3000" * len(m.group()), text)
    common = n in COMMON
    if common and re.search(rf"^{re.escape(n)}[:：](?:公告|代|本公司|更正|（?\(?更正|說明|澄清|受邀|擬|取得|處分|董事會)", text): return True
    i = text.find(n)
    while i >= 0:
        if not _is_longer(text, i, n, longer):
            if not common: return True
            left, right = text[max(0, i - 6):i], text[i + len(n):i + len(n) + 8]
            ok = (not left or not CJK.search(left[-1]) or LEFT.search(left)) and (not right or not CJK.search(right[0]) or RIGHT.search(right))
            if ok and (FIN.search(text[:i] + " " + text[i + len(n):]) or FIN_SRC.search(source)): return True
        i = text.find(n, i + 1)
    return False


def _is_longer(text, i, n, longer):
    for l in longer:
        k = l.find(n)
        while k >= 0:
            if i - k >= 0 and text.startswith(l, i - k): return True
            k = l.find(n, k + 1)
    return False


def longer_names(name, names):
    n = bare(name)
    return sorted({b for b in map(bare, names) if len(b) > len(n) and n in b}) if len(n) >= 2 else []


def about(title, name, code, longer=()):
    """Google 新聞標題格式「標題 - 媒體」"""
    t, _, src = title.rpartition(" - ")
    return mentions(t or title, name, code, longer, src if t else "")
