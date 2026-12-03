"""Core data models for Horizon."""

from datetime import datetime, timezone
from enum import Enum
import re
from typing import Annotated, Literal, Optional, List, Dict, Any, NamedTuple, Union
from pydantic import BaseModel, ConfigDict, HttpUrl, Field, field_validator


class SourceType(str, Enum):
    """Supported information source types."""

    GITHUB = "github"
    HACKERNEWS = "hackernews"
    RSS = "rss"
    REDDIT = "reddit"
    TELEGRAM = "telegram"
    TWITTER = "twitter"
    OPENBB = "openbb"
    OSSINSIGHT = "ossinsight"
    GDELT = "gdelt"
    GOOGLE_NEWS = "google_news"
    BILIBILI = "bilibili"
    YOUTUBE = "youtube"


class SourceDefinition(NamedTuple):
    """How a top-level source is represented in SourcesConfig."""

    config_field: str
    config_is_list: bool = False
    item_fields: tuple[str, ...] = ()


SOURCE_REGISTRY = {
    SourceType.GITHUB.value: SourceDefinition("github", config_is_list=True),
    SourceType.HACKERNEWS.value: SourceDefinition("hackernews"),
    SourceType.RSS.value: SourceDefinition("rss", config_is_list=True),
    SourceType.REDDIT.value: SourceDefinition("reddit", item_fields=("subreddits", "users")),
    SourceType.TELEGRAM.value: SourceDefinition("telegram", item_fields=("channels",)),
    SourceType.TWITTER.value: SourceDefinition("twitter", item_fields=("users", "keywords")),
    SourceType.OPENBB.value: SourceDefinition("openbb", item_fields=("watchlists",)),
    SourceType.OSSINSIGHT.value: SourceDefinition("ossinsight"),
    SourceType.GDELT.value: SourceDefinition("gdelt"),
    SourceType.GOOGLE_NEWS.value: SourceDefinition("google_news"),
    SourceType.BILIBILI.value: SourceDefinition("bilibili"),
    SourceType.YOUTUBE.value: SourceDefinition("youtube"),
}

ProfileRoute = Optional[Union[str, List[str]]]


class ClassificationResult(BaseModel):
    """Resolved processing profile for a content item."""

    profile: str
    method: Literal["source_override", "ai_match"]
    confidence: Optional[float] = Field(default=None, ge=0, le=1)
    reason: Optional[str] = None


class EvidenceLevel(str, Enum):
    """How well the scored item's key facts are evidenced.

    Drives the hard score caps in ``ContentAnalyzer._validate_analysis_response``
    (analysis.md 三条封顶规则的代码层实现): title-only / opinion-only items
    cap at 6, unconfirmed key facts cap at 7. ``verified`` means no cap applies.
    """

    TITLE_ONLY = "title_only"
    UNCONFIRMED = "unconfirmed"
    OPINION_ONLY = "opinion_only"
    VERIFIED = "verified"


# analysis.md 三条封顶的取值名（cap_triggered 只允许这三个值或 null）。
CAP_TRIGGERED_VALUES = ("标题级6分", "未证实7分", "纯观点6分")

# P319-1：opening_type 的合法取值（与 prompting/analysis.py 契约一致）。
OPENING_TYPES = ("热点", "反常识", "真实案例", "其他")


class ContentAnalysis(BaseModel):
    """Profile-driven first-pass analysis.

    ``score``/``reason``/``summary``/``tags`` are the original contract.
    The remaining fields are the v1.8 structured fields (2026-11-12 终轮整改):
    they used to exist only as prompt text in ``profiles/renxing/analysis.md``
    and were silently dropped by this model, so ``video_score`` never reached
    hotspots.json and no cap was ever enforced in code. All new fields are
    optional so older callers (analyzer failure fallbacks, webhook CLI) keep
    working unchanged.
    """

    score: Optional[float] = Field(default=None, ge=0, le=10, allow_inf_nan=False)
    reason: str
    summary: str
    tags: List[str] = Field(default_factory=list)
    evidence_level: Optional[EvidenceLevel] = None
    dimension_scores: Optional[Dict[str, float]] = None
    video_score: Optional[float] = Field(default=None, ge=0, le=12, allow_inf_nan=False)
    video_reason: Optional[str] = None
    video_subscores: Optional[Dict[str, Any]] = None
    # Script-visualization feasibility (全盘打磨方案_20261113 §七 联动断点 2):
    # deterministic code check, NOT model-judged — video_score ranked the
    # 040 round backwards (2401: 11.5 FAIL, 2402: 7.5 benchmark) because it
    # never asks whether the script can say the article's numbers out loud.
    # Computed by src/ai/video_feasibility.py from the article's number
    # table; shape: {level, numbers, number_count, placeable_templates,
    # template_count, reason}. level is one of 可视化可行 / 部分可行 /
    # 不可行. None means "not assessed" (e.g. analysis failed). video_score
    # itself is never changed by this field.
    video_feasibility: Optional[Dict[str, Any]] = None
    cap_triggered: Optional[str] = None
    source_kind: Optional[str] = None
    topic_category: Optional[str] = None
    time_anchor: Optional[str] = None
    # Dual-eval (AIHOT-style, 2026-11-12 终轮整改第二批): the same item is
    # scored twice against the same standard; ``score`` is the mean of the
    # two rounds, so the existing ``score >= threshold`` filter is exactly
    # the AIHOT rule ``round1 + round2 >= 2 * threshold``. Both round
    # scores are kept so a single-round jitter can be reviewed afterwards.
    # ``dual_eval`` is "dual" when both rounds succeeded, "single_eval"
    # when one round failed and the surviving round was used alone.
    score_rounds: Optional[List[float]] = None
    dual_eval: Optional[str] = None
    # P318-13：反馈标签进分析契约——category_5/motifs/formulas 由模型
    # 输出直取，不再靠手工转录（load_feedback 的 D5 三元组输入侧）。
    # 旧调用方（失败回退等）不填也照常工作。
    category_5: List[str] = Field(default_factory=list)
    motifs: List[str] = Field(default_factory=list)
    formulas: List[str] = Field(default_factory=list)
    # P319-1：开头类型（热点/反常识/真实案例/其他）——66.1% 开头规律
    # 的度量口径。先只加字段+透传，不做模型分类的二次判断；分类一致率
    # 须先在人工抽查上验准再谈纠偏。
    opening_type: Optional[str] = None

    @field_validator("cap_triggered")
    @classmethod
    def validate_cap_triggered(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in CAP_TRIGGERED_VALUES:
            raise ValueError(f"cap_triggered must be one of {CAP_TRIGGERED_VALUES}, got {value!r}")
        return value

    @field_validator("dual_eval")
    @classmethod
    def validate_dual_eval(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in {"dual", "single_eval"}:
            raise ValueError(f"dual_eval must be 'dual' or 'single_eval', got {value!r}")
        return value

    @field_validator("opening_type")
    @classmethod
    def validate_opening_type(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in OPENING_TYPES:
            raise ValueError(
                f"opening_type must be one of {list(OPENING_TYPES)}, got {value!r}"
            )
        return value

    @field_validator("score_rounds")
    @classmethod
    def validate_score_rounds(
        cls, value: Optional[List[float]]
    ) -> Optional[List[float]]:
        if value is None:
            return None
        if len(value) > 2:
            raise ValueError(f"score_rounds holds at most 2 rounds, got {len(value)}")
        for sub in value:
            if sub is None or sub < 0 or sub > 10:
                raise ValueError(f"score_rounds entries must be 0-10, got {sub!r}")
        return value

    @field_validator("dimension_scores")
    @classmethod
    def validate_dimension_scores(
        cls, value: Optional[Dict[str, float]]
    ) -> Optional[Dict[str, float]]:
        if value is None:
            return None
        allowed = {"证据", "机制", "决策", "张力", "金句"}
        unknown = sorted(set(value) - allowed)
        if unknown:
            raise ValueError(f"dimension_scores has unknown dimensions: {unknown}")
        for name, sub in value.items():
            if sub is None or sub < 0 or sub > 2:
                raise ValueError(f"dimension_scores[{name!r}] must be 0-2, got {sub!r}")
        return value


class ArtifactSource(BaseModel):
    """External source used while producing an artifact."""

    id: str
    title: str
    url: str


class ContentBlock(BaseModel):
    """A renderable section produced by an enrichment profile."""

    id: str
    type: Literal["section"] = "section"
    title: str
    content: str
    source_refs: List[str] = Field(default_factory=list)
    primary: bool = False


class ContentArtifact(BaseModel):
    """Localized, profile-defined enriched content."""

    language: str
    title: str
    blocks: List[ContentBlock] = Field(default_factory=list)
    sources: List[ArtifactSource] = Field(default_factory=list)


class ProcessingResult(BaseModel):
    """All AI processing state for a content item."""

    classification: ClassificationResult
    analysis: Optional[ContentAnalysis] = None
    artifacts: Dict[str, ContentArtifact] = Field(default_factory=dict)


class ContentItem(BaseModel):
    """Unified content item model from any source."""

    model_config = ConfigDict(extra="forbid")

    id: str  # Format: {source}:{subtype}:{native_id}
    source_type: SourceType
    title: str
    url: HttpUrl
    content: Optional[str] = None
    author: Optional[str] = None
    published_at: datetime
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = Field(default_factory=dict)
    profile: ProfileRoute = None
    processing: Optional[ProcessingResult] = None


class AIProvider(str, Enum):
    """Supported AI providers."""

    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    AZURE = "azure"
    ALI = "ali"
    GEMINI = "gemini"
    DOUBAO = "doubao"
    MINIMAX = "minimax"
    DEEPSEEK = "deepseek"
    OLLAMA = "ollama"


# Provider-specific defaults used by setup and provider-chain expansion.
AI_PROVIDER_DEFAULTS = {
    AIProvider.ANTHROPIC: {
        "model": "claude-3-5-sonnet-20241022",
        "api_key_env": "ANTHROPIC_API_KEY",
        "base_url": None,
    },
    AIProvider.OPENAI: {
        "model": "gpt-4",
        "api_key_env": "OPENAI_API_KEY",
        "base_url": None,
    },
    AIProvider.AZURE: {
        "model": "gpt-4",
        "api_key_env": "AZURE_OPENAI_API_KEY",
        "base_url": None,
        "azure_endpoint_env": "AZURE_OPENAI_ENDPOINT",
        "api_version": "2024-10-21",
    },
    AIProvider.ALI: {
        "model": "qwen-plus",
        "api_key_env": "DASHSCOPE_API_KEY",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    AIProvider.GEMINI: {
        "model": "gemini-1.5-flash",
        "api_key_env": "GOOGLE_API_KEY",
        "base_url": None,
    },
    AIProvider.DOUBAO: {
        "model": "doubao-pro-32k",
        "api_key_env": "DOUBAO_API_KEY",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
    },
    AIProvider.MINIMAX: {
        "model": "MiniMax-M3",
        "api_key_env": "MINIMAX_API_KEY",
        "base_url": "https://api.minimax.io/v1",
    },
    AIProvider.DEEPSEEK: {
        "model": "deepseek-chat",
        "api_key_env": "DEEPSEEK_API_KEY",
        "base_url": "https://api.deepseek.com",
    },
    AIProvider.OLLAMA: {
        "model": "llama3.1",
        "api_key_env": "",
        "base_url": "http://localhost:11434/v1",
    },
}


class AIConfig(BaseModel):
    """AI client configuration."""

    provider: AIProvider
    provider_chain: Optional[str] = None
    # P317：链式回退单次尝试超时（秒）。None = 不限（旧行为）。
    # 供应商只慢不报错时（如 LightVela 并发下拖垮整轮），超时的尝试
    # 直接走下一链路，不再吃掉整轮 60 分钟预算。
    chain_attempt_timeout_sec: Optional[float] = Field(default=None, gt=0)
    model: str
    base_url: Optional[str] = None
    api_key_env: str
    temperature: float = 0.3
    max_tokens: int = 4096
    throttle_sec: float = 0.0
    analysis_concurrency: int = 1
    enrichment_concurrency: int = 1
    languages: List[str] = Field(default_factory=lambda: ["en"])
    # Azure OpenAI specific; required when provider == AZURE
    azure_endpoint_env: Optional[str] = None
    api_version: Optional[str] = None

    @field_validator("languages")
    @classmethod
    def validate_languages(cls, languages: List[str]) -> List[str]:
        """Allow conventional language tags while excluding path syntax."""
        language_tag = re.compile(r"^[A-Za-z]{2,8}(?:[-_][A-Za-z0-9]{1,8})*$")
        invalid = [language for language in languages if not language_tag.fullmatch(language)]
        if invalid:
            raise ValueError(f"invalid language code: {invalid[0]!r}")
        return languages


class GitHubSourceConfig(BaseModel):
    """GitHub source configuration."""

    type: str  # "user_events", "repo_releases", etc.
    username: Optional[str] = None
    owner: Optional[str] = None
    repo: Optional[str] = None
    enabled: bool = True
    category: Optional[str] = None
    profile: ProfileRoute = None


class HackerNewsConfig(BaseModel):
    """Hacker News configuration."""

    enabled: bool = True
    fetch_top_stories: int = 30
    min_score: int = 100
    category: Optional[str] = None
    profile: ProfileRoute = None


class ExtractorType(str, Enum):
    TRAFILATURA = "trafilatura"


class TrafilaturaExtractorConfig(BaseModel):
    type: Literal[ExtractorType.TRAFILATURA] = ExtractorType.TRAFILATURA
    favor_precision: bool = False
    favor_recall: bool = False


ExtractorConfig = Annotated[
    Union[TrafilaturaExtractorConfig],
    Field(discriminator="type"),
]


class RSSSourceConfig(BaseModel):
    """RSS feed source configuration."""

    name: str
    url: HttpUrl
    enabled: bool = True
    category: Optional[str] = None
    content_extractor: Optional[str] = None
    profile: ProfileRoute = None


class RedditSubredditConfig(BaseModel):
    """Configuration for monitoring a specific subreddit."""

    subreddit: str
    enabled: bool = True
    sort: str = "hot"  # hot, new, top, rising
    time_filter: str = (
        "day"  # hour, day, week, month, year, all (only for top/controversial)
    )
    fetch_limit: int = 25
    min_score: int = 10
    category: Optional[str] = None
    profile: ProfileRoute = None


class RedditUserConfig(BaseModel):
    """Configuration for monitoring a specific Reddit user."""

    username: str  # without u/ prefix
    enabled: bool = True
    sort: str = "new"
    fetch_limit: int = 10
    category: Optional[str] = None
    profile: ProfileRoute = None


class RedditConfig(BaseModel):
    """Reddit source configuration."""

    enabled: bool = True
    subreddits: List[RedditSubredditConfig] = Field(default_factory=list)
    users: List[RedditUserConfig] = Field(default_factory=list)
    fetch_comments: int = 5  # top comments per post, 0 to disable


class TelegramChannelConfig(BaseModel):
    """Configuration for monitoring a specific Telegram channel."""

    channel: str  # channel username, e.g. "zaihuapd"
    enabled: bool = True
    fetch_limit: int = 20
    category: Optional[str] = None
    profile: ProfileRoute = None


class TelegramConfig(BaseModel):
    """Telegram source configuration."""

    enabled: bool = True
    channels: List[TelegramChannelConfig] = Field(default_factory=list)


class TwitterConfig(BaseModel):
    """Twitter source configuration.

    Two modes are supported:
    - "apify": Use Apify scweet actor (requires APIFY_TOKEN, more reliable)
    - "playwright": Use Playwright + browser cookies (free, no token needed)

    `keywords` uses Apify search mode. Playwright logs a warning and skips them.
    """

    enabled: bool = True
    mode: str = "apify"  # "apify" or "playwright"
    users: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    fetch_limit: int = 10
    category: Optional[str] = None
    profile: ProfileRoute = None
    fetch_reply_text: bool = False
    max_replies_per_tweet: int = 3
    max_tweets_to_expand: int = 10
    reply_min_likes: int = 0
    # Apify settings (used when mode == "apify")
    apify_token_env: str = "APIFY_TOKEN"
    actor_id: str = "altimis~scweet"
    # Playwright settings (used when mode == "playwright")
    cookie_dir: str = "data"
    cookie_file_pattern: str = "x_cookies_*.json"


class OpenBBWatchlist(BaseModel):
    """A named watchlist of tickers fetched from one OpenBB provider.

    Each watchlist produces one news.company() call per run, so group
    symbols by provider rather than creating one watchlist per symbol.
    """

    name: str
    symbols: List[str] = Field(default_factory=list)
    enabled: bool = True
    provider: str = "yfinance"
    fetch_limit: int = 20
    category: Optional[str] = None
    profile: ProfileRoute = None


class OpenBBConfig(BaseModel):
    """OpenBB Platform source configuration.

    Uses the installed `openbb` SDK to fetch news and filings for a set of
    tickers. The SDK is an optional dependency; if it is not installed the
    scraper will no-op with a console warning rather than crash the run.

    Provider credentials (FMP, Benzinga, Polygon, Intrinio, Tiingo, etc.)
    are resolved by openbb from environment variables / its own user
    settings file, so Horizon does not need to pass them explicitly.
    """

    enabled: bool = True
    watchlists: List[OpenBBWatchlist] = Field(default_factory=list)
    fetch_filings: bool = False
    filings_provider: str = "sec"


class OSSInsightConfig(BaseModel):
    """OSS Insight trending repos source configuration.

    Pulls top star-gain repositories from the OSS Insight public API and
    emits them as ContentItems. Optional `keywords` filter limits results
    to repos whose description, repo name, or collection names contain at
    least one of the listed substrings (case-insensitive). Leave
    `keywords` empty to ingest everything trending in the configured
    languages.
    """

    enabled: bool = False
    period: str = "past_24_hours"  # past_24_hours, past_28_days
    languages: List[str] = Field(
        default_factory=lambda: ["All", "Python", "TypeScript"]
    )
    keywords: List[str] = Field(default_factory=list)
    min_stars: int = 5
    max_items: int = 30
    category: Optional[str] = None
    profile: ProfileRoute = None


class GDELTConfig(BaseModel):
    """GDELT 2.0 DOC API source configuration.

    Queries the key-less GDELT DOC API
    (https://api.gdeltproject.org/api/v2/doc/doc) for recent news articles
    matching a search query and emits them as ContentItems. No API key is
    required. The DOC API caps results at 250 records per request, so keep
    `max_records` modest.
    """

    enabled: bool = False
    query: str = "artificial intelligence"
    mode: str = "ArtList"
    max_records: int = 75  # GDELT DOC API caps at 250; keep modest
    timespan: Optional[str] = None  # e.g. "24h"; overrides since-derived window
    language: Optional[str] = None  # sourcelang filter, e.g. "english"; None = no filter
    country: Optional[str] = None  # sourcecountry filter; None = no filter
    category: Optional[str] = None  # Horizon category label for downstream grouping
    profile: ProfileRoute = None


class GoogleNewsExtraQuery(BaseModel):
    """额外一路 Google News 搜索（2026-12-03 v2 定案 #3：雷达补职场方向来源）。"""

    query: str
    category: Optional[str] = None
    max_results: int = 30
    name: Optional[str] = None


class GoogleNewsConfig(BaseModel):
    """Google News RSS search source configuration.

    Builds Google News RSS search URLs
    (https://news.google.com/rss/search) for a query and parses the
    resulting feed via feedparser. No API key is required.
    """

    enabled: bool = False
    query: str = "artificial intelligence"
    language: str = "en"  # hl
    country: str = "US"  # gl
    ceid: Optional[str] = None  # when None scraper derives it as "{country}:{language}"
    max_results: int = 100  # cap ~100
    category: Optional[str] = None
    profile: ProfileRoute = None
    # Name of a registered content extractor (e.g. "trafilatura") used to fetch
    # the full article text behind each feed entry. Same key as
    # RSSSourceConfig.content_extractor; None keeps the feed summary only.
    content_extractor: Optional[str] = None
    # 额外搜索（每路独立 max_results / category；与主查询按链接去重）。空列表＝旧行为。
    extra_queries: List[GoogleNewsExtraQuery] = Field(default_factory=list)


class BilibiliConfig(BaseModel):
    """Bilibili ranking/popular video source configuration.

    Pulls video candidates from the key-less Bilibili public APIs
    (``/x/web-interface/ranking/v2`` per分区 + ``/x/web-interface/popular``).
    No API key, no login. Verified 2026-11-20: ``popular`` yields 8/20
    items inside 24 h and ranking rid=0 yields 4/100; rid=36/160/188
    answer code 0 but froze 2025-04-02, so only rid=0 is on by default.
    rid=201 （财经） answers code -400 and must NOT be configured.
    Video metrics (view/like/duration) ride in ``ContentItem.metadata``;
    no full-text extraction runs.
    """

    enabled: bool = False
    rids: List[int] = [0]  # only rid=0 is fresh daily; 36/160/188 froze 2025-04-02
    include_popular: bool = True
    popular_page_size: int = 20
    min_view: int = 0  # 0 = no view-count filter; ranking is heat-ordered
    category: Optional[str] = None
    profile: ProfileRoute = None


class YoutubeConfig(BaseModel):
    """YouTube Data API v3 video source configuration.

    Official, key-based API (10,000 quota units/day on the free tier;
    no card needed for the key). The key is read from the environment
    at fetch time (``api_key_env``, default ``YOUTUBE_API_KEY``) and is
    never written into the repo or the config.

    Quota ledger per daily run (defaults: 5 queries x maxResults 10):
    5 x search.list (100 units each) + 1 x videos.list (1 unit) =
    501 units/day, about 5% of the daily quota. Each extra query adds
    100 units.

    Channel RSS is deliberately NOT used: ``youtube.com/robots.txt``
    disallows ``/feeds/videos.xml`` (same standard that stopped the
    Sogou probe and the Weibo ajax hotlist). ``chart=mostPopular`` +
    ``regionCode=CN`` is also not used: YouTube is not available in
    mainland China, so that combination yields nothing; keyword search
    with ``order=date`` is the source.
    """

    enabled: bool = False
    # The five renxing columns; one search.list call (100 units) each.
    queries: List[str] = ["看职场", "带队伍", "做生意", "做销售", "去创业"]
    max_results: int = 10  # per query; videos.list batches up to 50 ids
    api_key_env: str = "YOUTUBE_API_KEY"
    category: Optional[str] = None
    profile: ProfileRoute = None


class SourcesConfig(BaseModel):
    """All sources configuration."""

    github: List[GitHubSourceConfig] = Field(default_factory=list)
    hackernews: HackerNewsConfig = Field(default_factory=HackerNewsConfig)
    rss: List[RSSSourceConfig] = Field(default_factory=list)
    reddit: RedditConfig = Field(default_factory=RedditConfig)
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    twitter: Optional[TwitterConfig] = None
    openbb: Optional[OpenBBConfig] = None
    ossinsight: OSSInsightConfig = Field(default_factory=OSSInsightConfig)
    gdelt: Optional[GDELTConfig] = None
    google_news: Optional[GoogleNewsConfig] = None
    bilibili: Optional[BilibiliConfig] = None
    youtube: Optional[YoutubeConfig] = None


class WebhookConfig(BaseModel):
    """Webhook notification configuration."""

    url_env: Optional[str] = (
        None  # Environment variable name containing the webhook URL
    )
    request_body: Optional[Union[str, dict, list]] = (
        None  # POST body: real JSON object or string with #{key} placeholders; if empty, will use GET
    )
    headers: Optional[str] = None  # Custom headers, "Key: Value" per line
    delivery: str = "summary"  # summary, or summary_and_items
    overview_position: str = "first"  # For summary_and_items: first, or last
    platform: str = "generic"  # generic, feishu, lark, dingtalk, slack, discord
    layout: str = "markdown"  # markdown, or collapsible
    fallback_layout: str = (
        "markdown"  # Layout to use when the requested layout is unsupported
    )
    languages: Optional[List[str]] = (
        None  # Optional language filter for webhook delivery; defaults to all AI languages
    )
    enabled: bool = False

    @field_validator("delivery")
    @classmethod
    def validate_delivery(cls, v: str) -> str:
        allowed = {"summary", "summary_and_items"}
        if v not in allowed:
            raise ValueError(f"webhook.delivery must be one of {allowed}, got '{v}'")
        return v

    @field_validator("platform")
    @classmethod
    def validate_platform(cls, v: str) -> str:
        allowed = {"generic", "feishu", "lark", "dingtalk", "slack", "discord"}
        if v not in allowed:
            raise ValueError(f"webhook.platform must be one of {allowed}, got '{v}'")
        return v

    @field_validator("layout")
    @classmethod
    def validate_layout(cls, v: str) -> str:
        allowed = {"markdown", "collapsible"}
        if v not in allowed:
            raise ValueError(f"webhook.layout must be one of {allowed}, got '{v}'")
        return v

    @field_validator("fallback_layout")
    @classmethod
    def validate_fallback_layout(cls, v: str) -> str:
        allowed = {"markdown", "collapsible"}
        if v not in allowed:
            raise ValueError(
                f"webhook.fallback_layout must be one of {allowed}, got '{v}'"
            )
        return v

    @field_validator("overview_position")
    @classmethod
    def validate_overview_position(cls, v: str) -> str:
        allowed = {"first", "last"}
        if v not in allowed:
            raise ValueError(
                f"webhook.overview_position must be one of {allowed}, got '{v}'"
            )
        return v


class WeChatConfig(BaseModel):
    """Optional iLink delivery; credentials live in the data directory's session file."""

    enabled: bool = False
    languages: Optional[List[str]] = None
    chunk_size: int = Field(default=4000, gt=0, le=4000)


class EmailConfig(BaseModel):
    """Email configuration for updates/subscriptions."""

    imap_server: str
    imap_port: int = 993
    imap_enabled: bool = True
    smtp_server: str
    smtp_port: int = 465
    smtp_username: Optional[str] = None
    email_address: str
    password_env: str = "EMAIL_PASSWORD"
    sender_name: str = "Horizon Daily"
    subscribe_keyword: str = "SUBSCRIBE"
    unsubscribe_keyword: str = "UNSUBSCRIBE"
    enabled: bool = False


class CategoryGroupConfig(BaseModel):
    """A quota group containing one or more source categories."""

    name: Optional[str] = None
    limit: int = Field(gt=0)
    categories: List[str] = Field(min_length=1)


class ProfileSettingsConfig(BaseModel):
    """User preferences applied to a processing profile at runtime."""

    model_config = ConfigDict(extra="forbid")

    threshold: Optional[float] = Field(default=None, ge=0, le=10)
    topic_dedup: bool = True


class ProcessingConfig(BaseModel):
    """Profile discovery and fallback settings."""

    model_config = ConfigDict(extra="forbid")

    profiles_dir: str = "profiles"
    default_profile: str = "tech-news"
    profile_settings: Dict[str, ProfileSettingsConfig] = Field(default_factory=dict)


class DisplayConfig(BaseModel):
    """Controls terminal output presentation."""

    model_config = ConfigDict(extra="forbid")

    icon_style: Literal["emoji", "nerd", "ascii"] = "emoji"


class CollectionConfig(BaseModel):
    """Controls which source items are fetched."""

    model_config = ConfigDict(extra="forbid")

    time_window_hours: int = 24


class DigestConfig(BaseModel):
    """Controls grouping and limits in the final digest."""

    model_config = ConfigDict(extra="forbid")

    max_items: Optional[int] = Field(default=None, gt=0)
    category_groups: Dict[str, CategoryGroupConfig] = Field(default_factory=dict)
    default_group: str = "other"
    default_group_limit: Optional[int] = Field(default=None, gt=0)
    profile_order: List[str] = Field(default_factory=list)

    @field_validator("profile_order")
    @classmethod
    def validate_profile_order(cls, value: List[str]) -> List[str]:
        if any(not profile_id.strip() for profile_id in value):
            raise ValueError("digest.profile_order entries must be non-empty strings")
        if len(value) != len(set(value)):
            raise ValueError("digest.profile_order entries must be unique")
        return value


class Config(BaseModel):
    """Main configuration model."""

    model_config = ConfigDict(extra="forbid")

    ai: AIConfig
    sources: SourcesConfig
    collection: CollectionConfig = Field(default_factory=CollectionConfig)
    digest: DigestConfig = Field(default_factory=DigestConfig)
    processing: ProcessingConfig = Field(default_factory=ProcessingConfig)
    display: DisplayConfig = Field(default_factory=DisplayConfig)
    extractors: Dict[str, ExtractorConfig] = Field(default_factory=dict)
    email: Optional[EmailConfig] = None
    webhook: Optional[WebhookConfig] = None
    wechat: Optional[WeChatConfig] = None
