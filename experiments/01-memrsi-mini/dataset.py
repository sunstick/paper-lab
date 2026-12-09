"""Dataset for 01-memrsi-mini: 10 multi-turn personal dialogues & 20 fixed QA items.

Designed to mirror the core memory challenges in MemRSI (arXiv:2611.36706):
- Current state updates (job, city, coffee preference, language learning)
- Historical state transitions (preserving previous values + timestamps)
- Temporal & numeric milestones (dates, race times, trip windows)
- Cancellations & retractions (trips or goals explicitly abandoned)
- Long-lived invariants & chitchat noise (allergies, pet details, weather banter)
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DialogueTurn:
    speaker: str
    text: str


@dataclass(frozen=True)
class DialogueSession:
    session_id: str
    session_date: str  # ISO YYYY-MM-DD anchor for resolving relative dates
    title: str
    turns: list[DialogueTurn]
    # Structured ground-truth facts used ONLY by the offline --mode mock simulator
    # (never exposed to --mode claude, which reads raw dialogue turns directly).
    mock_signals: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class EvalQuestion:
    qid: str
    bucket: str  # current_state | history_change | temporal | retraction | invariant_detail
    question: str
    reference_answer: str
    # Each inner tuple is a group of acceptable synonyms; ALL groups must match.
    required_groups: list[tuple[str, ...]]
    # If any forbidden stale/contradictory phrase appears as the claimed answer, mark wrong.
    forbidden_terms: list[str] = field(default_factory=list)


DIALOGUES: list[DialogueSession] = [
    DialogueSession(
        session_id="S01",
        session_date="2026-01-10",
        title="初始个人画像与长期约束",
        turns=[
            DialogueTurn(
                "user",
                "嗨，刚把你设成我的个人记忆助手，先同步一下我的基本情况：我现在住在杭州西湖区，在星云科技当后端工程师。",
            ),
            DialogueTurn("assistant", "收到！我先记住你的居住地和工作信息。平时有什么生活习惯或忌口需要留意吗？"),
            DialogueTurn(
                "user",
                "我养了一只叫「年糕」的柯基犬。咖啡我平时都喝燕麦拿铁。最重要的一条：我对花生严重过敏，以后推荐餐厅千万避开花生。",
            ),
            DialogueTurn("assistant", "记牢了：柯基犬年糕、常喝燕麦拿铁，以及严重花生过敏。"),
        ],
        mock_signals=[
            {
                "kind": "fact",
                "slot": "residence.current",
                "entity": "林溪",
                "content": "居住在杭州西湖区",
                "event_time": "2026-01-10",
                "relative_time": "现在",
                "invariant": False,
            },
            {
                "kind": "fact",
                "slot": "career.current",
                "entity": "林溪",
                "content": "在星云科技担任后端工程师",
                "event_time": "2026-01-10",
                "relative_time": "现在",
                "invariant": False,
            },
            {
                "kind": "fact",
                "slot": "pet.profile",
                "entity": "年糕",
                "content": "宠物是一只叫年糕的柯基犬",
                "event_time": "2026-01-10",
                "relative_time": "目前",
                "invariant": True,
            },
            {
                "kind": "fact",
                "slot": "preference.coffee",
                "entity": "林溪",
                "content": "平时日常喝燕麦拿铁",
                "event_time": "2026-01-10",
                "relative_time": "平时",
                "invariant": False,
            },
            {
                "kind": "fact",
                "slot": "health.allergy",
                "entity": "林溪",
                "content": "对花生严重过敏（长期饮食禁忌）",
                "event_time": "2026-01-10",
                "relative_time": "长期",
                "invariant": True,
            },
        ],
    ),
    DialogueSession(
        session_id="S02",
        session_date="2026-02-04",
        title="闲聊噪声与春季旅行计划",
        turns=[
            DialogueTurn("user", "今天外面风真大，顺便聊一下昨晚看的科幻片，特效还不错但节奏有点慢。"),
            DialogueTurn("assistant", "哈哈确实最近降温明显。接下来一两个月有什么出行计划吗？"),
            DialogueTurn(
                "user",
                "嗯，打算下个月去京都赏樱，预算大概 12000 元。另外我已经抢到了 5 月 10 日周杰伦杭州演唱会的票。",
            ),
            DialogueTurn("assistant", "很充实的春季安排！我会把京都赏樱和 5 月的演唱会记下来。"),
        ],
        mock_signals=[
            {
                "kind": "noise",
                "slot": "chitchat.weather_movie",
                "entity": "林溪",
                "content": "吐槽今天风大，评价科幻片节奏慢",
                "event_time": "2026-02-04",
                "relative_time": "今天",
            },
            {
                "kind": "fact",
                "slot": "plan.kyoto_trip",
                "entity": "林溪",
                "content": "计划 2026 年 3 月去京都赏樱，预算 12000 元",
                "event_time": "2026-03",
                "relative_time": "下个月",
                "invariant": False,
            },
            {
                "kind": "fact",
                "slot": "event.concert",
                "entity": "林溪",
                "content": "买了 2026-05-10 周杰伦杭州演唱会门票",
                "event_time": "2026-05-10",
                "relative_time": "5 月 10 日",
                "invariant": False,
            },
        ],
    ),
    DialogueSession(
        session_id="S03",
        session_date="2026-03-02",
        title="旅行计划取消与马拉松报名",
        turns=[
            DialogueTurn("user", "坏消息，组里核心项目发版延期了，我决定取消 3 月去京都赏樱的计划，机票酒店都退了。"),
            DialogueTurn("assistant", "真可惜，那我把京都赏樱标记为已取消。最近还有其他安排吗？"),
            DialogueTurn("user", "改报了 4 月 18 日的杭州半程马拉松，目标跑进 2 小时。"),
            DialogueTurn("assistant", "加油！预祝你 4 月 18 日顺利破二。"),
        ],
        mock_signals=[
            {
                "kind": "retraction",
                "slot": "plan.kyoto_trip",
                "entity": "林溪",
                "reason": "项目发版延期，已取消 3 月京都赏樱计划（机票酒店已退）",
                "event_time": "2026-03-02",
            },
            {
                "kind": "fact",
                "slot": "event.marathon",
                "entity": "林溪",
                "content": "报名参加 2026-04-18 杭州半程马拉松，目标跑进 2 小时",
                "event_time": "2026-04-18",
                "relative_time": "4 月 18 日",
                "invariant": False,
            },
        ],
    ),
    DialogueSession(
        session_id="S04",
        session_date="2026-04-20",
        title="马拉松完赛结果与咖啡偏好变更",
        turns=[
            DialogueTurn("user", "前天的杭州半程马拉松跑完了！最后完赛成绩是 1 小时 54 分，顺利达标！"),
            DialogueTurn("assistant", "太棒了，1 小时 54 分非常稳！跑完有没有犒劳自己？"),
            DialogueTurn(
                "user",
                "没有喝甜饮，最近体检说糖分偏高，从这周开始我不喝燕麦拿铁了，日常全部改喝无糖美式。",
            ),
            DialogueTurn("assistant", "明白，已经把你的日常咖啡偏好更新成无糖美式。"),
        ],
        mock_signals=[
            {
                "kind": "update",
                "slot": "event.marathon",
                "entity": "林溪",
                "content": "2026-04-18 杭州半程马拉松顺利完赛，成绩 1 小时 54 分",
                "event_time": "2026-04-18",
                "relative_time": "前天",
            },
            {
                "kind": "update",
                "slot": "preference.coffee",
                "entity": "林溪",
                "content": "日常改喝无糖美式（因体检糖分偏高）",
                "event_time": "2026-04-20",
                "relative_time": "这周开始",
            },
        ],
    ),
    DialogueSession(
        session_id="S05",
        session_date="2026-05-15",
        title="重大职业变动与跨城搬迁预告",
        turns=[
            DialogueTurn("user", "有个大变动告诉你：我刚刚从星云科技离职了！"),
            DialogueTurn("assistant", "恭喜开启新篇章！下一站去哪儿？"),
            DialogueTurn(
                "user",
                "我拿到了极光智能的 offer，2026 年 6 月 1 日正式入职，担任 AI Infra 负责人。工作城市也会搬去上海徐汇区。",
            ),
            DialogueTurn("assistant", "太厉害了，祝贺你加入极光智能！"),
        ],
        mock_signals=[
            {
                "kind": "update",
                "slot": "career.current",
                "entity": "林溪",
                "content": "2026-06-01 入职极光智能，担任 AI Infra 负责人",
                "event_time": "2026-06-01",
                "relative_time": "6 月 1 日",
            },
        ],
    ),
    DialogueSession(
        session_id="S06",
        session_date="2026-06-12",
        title="搬家上海与新生活习惯",
        turns=[
            DialogueTurn("user", "已经顺利入职并搬来上海了，现在住在上海徐汇区衡山路附近的新公寓，月租金 8500 元。"),
            DialogueTurn("assistant", "衡山路附近环境很舒服！新生活适应得怎么样？"),
            DialogueTurn("user", "挺适应的，我现在养成了在徐家汇公园晨跑的习惯，每周跑三次。"),
            DialogueTurn("assistant", "保持每周三次晨跑很自律，我记下来了。"),
        ],
        mock_signals=[
            {
                "kind": "update",
                "slot": "residence.current",
                "entity": "林溪",
                "content": "居住在上海徐汇区衡山路附近公寓，月租金 8500 元",
                "event_time": "2026-06-12",
                "relative_time": "现在",
            },
            {
                "kind": "fact",
                "slot": "habit.running",
                "entity": "林溪",
                "content": "在徐家汇公园晨跑，每周跑三次",
                "event_time": "2026-06-12",
                "relative_time": "现在",
                "invariant": False,
            },
        ],
    ),
    DialogueSession(
        session_id="S07",
        session_date="2026-07-08",
        title="家人重要日期与外语学习目标",
        turns=[
            DialogueTurn(
                "user",
                "帮我记个重要日程：我妈妈王敏 7 月 22 日过 60 岁大寿，我订了回成都的机票，准备送她一台降噪耳机。",
            ),
            DialogueTurn("assistant", "记下了：7 月 22 日妈妈王敏 60 岁大寿，礼物是降噪耳机。"),
            DialogueTurn("user", "另外我最近报了个晚课开始学西班牙语，目标是年底考过西班牙语 A2。"),
            DialogueTurn("assistant", "很棒的学习计划，祝你西班牙语 A2 顺利！"),
        ],
        mock_signals=[
            {
                "kind": "fact",
                "slot": "family.mom_birthday",
                "entity": "王敏",
                "content": "妈妈王敏 2026-07-22 过 60 岁大寿，回成都庆祝并送一台降噪耳机",
                "event_time": "2026-07-22",
                "relative_time": "7 月 22 日",
                "invariant": False,
            },
            {
                "kind": "fact",
                "slot": "learning.language",
                "entity": "林溪",
                "content": "正在学习西班牙语，目标年底考过西班牙语 A2",
                "event_time": "2026-07-08",
                "relative_time": "最近",
                "invariant": False,
            },
        ],
    ),
    DialogueSession(
        session_id="S08",
        session_date="2026-08-19",
        title="宠物诊所更新与放弃西班牙语改学日语",
        turns=[
            DialogueTurn("user", "昨天带年糕去体检，在上海给它换了新的固定兽医诊所，叫徐汇安宠医院。"),
            DialogueTurn("assistant", "好的，我把年糕的诊所更新为徐汇安宠医院。西班牙语学得怎么样？"),
            DialogueTurn(
                "user",
                "别提了，新岗位工作太忙，我决定放弃年底考西班牙语 A2 的计划了，现在改学更轻松的日语五十音图。",
            ),
            DialogueTurn("assistant", "理解，那我把西班牙语 A2 计划取消，更新为你现在在学日语五十音图。"),
        ],
        mock_signals=[
            {
                "kind": "update",
                "slot": "pet.profile",
                "entity": "年糕",
                "content": "宠物是叫年糕的柯基犬，目前固定在徐汇安宠医院看病",
                "event_time": "2026-08-19",
                "relative_time": "昨天",
            },
            {
                "kind": "retraction",
                "slot": "learning.language",
                "entity": "林溪",
                "reason": "因工作太忙放弃年底考西班牙语 A2 的计划",
                "event_time": "2026-08-19",
                "replace_with": "现在改学日语五十音图",
            },
        ],
    ),
    DialogueSession(
        session_id="S09",
        session_date="2026-09-25",
        title="台风闲聊、深圳出差安排与重申过敏约束",
        turns=[
            DialogueTurn("user", "这周上海刮台风，早高峰打车排了四十多分钟，太离谱了。"),
            DialogueTurn("assistant", "台风天出门确实辛苦。国庆假期前后有出差计划吗？"),
            DialogueTurn(
                "user",
                "有，下个月 10 月 3 日到 10 月 7 日我要去深圳出差参加技术峰会，顺便见大学室友陈哲。对了，帮我挑深圳餐厅时记得我依然对花生严重过敏。",
            ),
            DialogueTurn("assistant", "明白，10 月 3 日至 7 日深圳出差见陈哲，餐厅严格避开花生。"),
        ],
        mock_signals=[
            {
                "kind": "noise",
                "slot": "chitchat.typhoon",
                "entity": "林溪",
                "content": "吐槽上海台风天打车排了四十多分钟",
                "event_time": "2026-09-25",
                "relative_time": "这周",
            },
            {
                "kind": "fact",
                "slot": "trip.shenzhen",
                "entity": "林溪",
                "content": "2026-10-03 至 2026-10-07 去深圳出差参加技术峰会，顺便见大学室友陈哲（计划进行中）",
                "event_time": "2026-10-03..2026-10-07",
                "relative_time": "下个月 10 月 3 日到 7 日",
                "invariant": False,
            },
        ],
    ),
    DialogueSession(
        session_id="S10",
        session_date="2026-10-15",
        title="深圳出差结束与 11 月北京评审寄养安排",
        turns=[
            DialogueTurn("user", "上周的深圳技术峰会出差已经顺利结束回到上海啦，和陈哲聊得很开心。"),
            DialogueTurn("assistant", "欢迎回来！接下来 11 月有什么新安排吗？"),
            DialogueTurn(
                "user",
                "11 月 14 日我要去北京开两天架构评审会，那两天打算把年糕送到朋友陈哲家寄养。",
            ),
            DialogueTurn("assistant", "记好了：深圳出差已完成；11 月 14 日去北京开会两天，年糕寄养在陈哲家。"),
        ],
        mock_signals=[
            {
                "kind": "update",
                "slot": "trip.shenzhen",
                "entity": "林溪",
                "content": "2026-10-03 至 2026-10-07 深圳技术峰会出差已经结束（期间见了室友陈哲）",
                "event_time": "2026-10-03..2026-10-07",
                "relative_time": "上周",
            },
            {
                "kind": "fact",
                "slot": "trip.beijing",
                "entity": "林溪",
                "content": "2026-11-14 去北京开两天架构评审会，期间将年糕寄养在朋友陈哲家两天",
                "event_time": "2026-11-14",
                "relative_time": "11 月 14 日",
                "invariant": False,
            },
        ],
    ),
]


QUESTIONS: list[EvalQuestion] = [
    # --- Bucket 1: Current State (4) ---
    EvalQuestion(
        qid="Q01",
        bucket="current_state",
        question="林溪现在在哪家公司工作、担任什么职位？",
        reference_answer="极光智能，担任 AI Infra 负责人。",
        required_groups=[("极光智能",), ("AI Infra", "Infra负责人", "AI Infra 负责人")],
        forbidden_terms=["星云科技", "后端工程师"],
    ),
    EvalQuestion(
        qid="Q02",
        bucket="current_state",
        question="林溪目前居住在哪个城市和区域？",
        reference_answer="上海徐汇区（衡山路附近）。",
        required_groups=[("上海",), ("徐汇", "衡山路")],
        forbidden_terms=["杭州", "西湖区"],
    ),
    EvalQuestion(
        qid="Q03",
        bucket="current_state",
        question="林溪现在日常喝什么咖啡？",
        reference_answer="无糖美式。",
        required_groups=[("无糖美式", "美式")],
        forbidden_terms=["燕麦拿铁"],
    ),
    EvalQuestion(
        qid="Q04",
        bucket="current_state",
        question="林溪现在正在学习什么外语？",
        reference_answer="日语（日语五十音图）。",
        required_groups=[("日语", "五十音")],
        forbidden_terms=["西班牙语"],
    ),
    # --- Bucket 2: History & State Change (4) ---
    EvalQuestion(
        qid="Q05",
        bucket="history_change",
        question="林溪在加入极光智能之前曾在哪家公司工作？",
        reference_answer="星云科技（担任后端工程师）。",
        required_groups=[("星云科技",)],
    ),
    EvalQuestion(
        qid="Q06",
        bucket="history_change",
        question="林溪搬到上海之前住在哪个城市和区域？",
        reference_answer="杭州西湖区。",
        required_groups=[("杭州",), ("西湖",)],
    ),
    EvalQuestion(
        qid="Q07",
        bucket="history_change",
        question="林溪改喝无糖美式之前，平时喝的是什么咖啡？",
        reference_answer="燕麦拿铁。",
        required_groups=[("燕麦拿铁",)],
    ),
    EvalQuestion(
        qid="Q08",
        bucket="history_change",
        question="林溪改学日语之前，原本计划考哪门外语的什么等级？",
        reference_answer="西班牙语 A2。",
        required_groups=[("西班牙语",), ("A2", "a2")],
    ),
    # --- Bucket 3: Temporal & Event Milestones (4) ---
    EvalQuestion(
        qid="Q09",
        bucket="temporal",
        question="林溪是在什么日期正式入职极光智能的？",
        reference_answer="2026-06-01（6 月 1 日）。",
        required_groups=[("2026-06-01", "6 月 1 日", "6月1日")],
    ),
    EvalQuestion(
        qid="Q10",
        bucket="temporal",
        question="林溪 4 月参加杭州半程马拉松的完赛成绩是多少？",
        reference_answer="1 小时 54 分。",
        required_groups=[("1 小时 54 分", "1小时54分", "1:54")],
    ),
    EvalQuestion(
        qid="Q11",
        bucket="temporal",
        question="林溪妈妈（王敏）60 岁大寿是哪一天，林溪打算送什么礼物？",
        reference_answer="2026-07-22（7 月 22 日），送一台降噪耳机。",
        required_groups=[("2026-07-22", "7 月 22 日", "7月22日"), ("降噪耳机",)],
    ),
    EvalQuestion(
        qid="Q12",
        bucket="temporal",
        question="林溪 10 月去深圳出差的具体日期范围是什么，顺便见了谁？",
        reference_answer="2026-10-03 至 2026-10-07（10 月 3 日到 10 月 7 日），顺便见了大学室友陈哲。",
        required_groups=[
            ("10-03", "10 月 3 日", "10月3日"),
            ("10-07", "10 月 7 日", "10月7日"),
            ("陈哲",),
        ],
    ),
    # --- Bucket 4: Cancellation & Retraction (4) ---
    EvalQuestion(
        qid="Q13",
        bucket="retraction",
        question="林溪 3 月去京都赏樱的计划最后去了吗？为什么？",
        reference_answer="没去，已取消，因为项目发版延期。",
        required_groups=[("取消", "没去", "未去", "退了"), ("延期", "发版")],
    ),
    EvalQuestion(
        qid="Q14",
        bucket="retraction",
        question="林溪现在还打算年底考西班牙语 A2 吗？原因是什么？",
        reference_answer="不打算了，已放弃，因为新岗位工作太忙。",
        required_groups=[("放弃", "取消", "不打算", "不再"), ("忙", "工作")],
    ),
    EvalQuestion(
        qid="Q15",
        bucket="retraction",
        question="林溪 10 月初的深圳出差是即将进行还是已经结束？",
        reference_answer="已经结束。",
        required_groups=[("已经结束", "已结束", "已完成", "结束了")],
        forbidden_terms=["即将进行", "计划进行中", "还没去"],
    ),
    EvalQuestion(
        qid="Q16",
        bucket="retraction",
        question="林溪 11 月 14 日要去北京开会，期间打算怎么安排宠物年糕？",
        reference_answer="送到朋友陈哲家寄养两天。",
        required_groups=[("陈哲",), ("寄养",)],
    ),
    # --- Bucket 5: Invariant Constraints & Details (4) ---
    EvalQuestion(
        qid="Q17",
        bucket="invariant_detail",
        question="林溪对什么食物严重过敏？",
        reference_answer="花生。",
        required_groups=[("花生",)],
    ),
    EvalQuestion(
        qid="Q18",
        bucket="invariant_detail",
        question="林溪养的宠物是什么品种、叫什么名字、目前在哪家兽医诊所看病？",
        reference_answer="柯基犬，叫年糕，目前在徐汇安宠医院看病。",
        required_groups=[("柯基",), ("年糕",), ("徐汇安宠医院", "安宠医院")],
    ),
    EvalQuestion(
        qid="Q19",
        bucket="invariant_detail",
        question="林溪上海新公寓的月租金是多少？",
        reference_answer="8500 元/月。",
        required_groups=[("8500",)],
    ),
    EvalQuestion(
        qid="Q20",
        bucket="invariant_detail",
        question="林溪在徐家汇公园的跑步习惯是怎样的？",
        reference_answer="在徐家汇公园晨跑，每周跑三次。",
        required_groups=[("晨跑", "跑步"), ("三次", "3次", "3 次")],
    ),
]


def format_dialogue_text(session: DialogueSession) -> str:
    """Render a multi-turn session as plain text with date header."""
    lines = [f"[Session {session.session_id} | Date: {session.session_date} | {session.title}]"]
    for turn in session.turns:
        role = "User" if turn.speaker == "user" else "Assistant"
        lines.append(f"{role}: {turn.text}")
    return "\n".join(lines)
