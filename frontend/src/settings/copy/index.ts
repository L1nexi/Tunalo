import type { Cue, Dimension, Locale, SceneSituation, WeatherType } from "@/api/profile"
import type { DisturbancePreset, ScenePresetId } from "../model"
import { SCENE_DIMENSIONS } from "../model"

export interface SettingsCopy {
  appName: string
  windowTitle: string
  nav: {
    groups: { app: string; connection: string; scheduling: string }
    general: string
    wallpaper: string
    weather: string
    scenes: string
    scheduling: string
    activity: string
    openMenu: string
    closeMenu: string
  }
  status: {
    saved: string
    saving: string
    undo: string
    redo: string
    undone: (label: string) => string
    redone: (label: string) => string
  }
  common: {
    cancel: string
    done: string
    retry: string
    remove: string
    edit: string
    clear: string
    custom: string
    discardTitle: string
    discardDescription: string
    keepEditing: string
    discardChanges: string
  }
  loading: { title: string }
  unavailable: { title: string; description: string; retry: string }
  gate: {
    title: string
    description: string
    start: string
    starting: string
  }
  onboarding: {
    stepOf: (current: number, total: number) => string
    skip: string
    next: string
    finish: string
    steps: {
      scenes: { title: string; body: string }
      weather: { title: string; body: string }
      scheduling: { title: string; body: string }
    }
  }
  general: {
    title: string
    description: string
    groupTitle: string
    language: string
    languageDescription: string
    appearance: string
    appearanceDescription: string
    themeAuto: string
    themeLight: string
    themeDark: string
    autostart: string
    autostartDescription: string
    desktopOnly: string
    loading: string
    saving: string
    loadError: string
    saveError: string
    undoLanguage: (lang: Locale) => string
  }
  wallpaper: {
    title: string
    description: string
    executableGroup: string
    pathLabel: string
    pathDescription: string
    pathPlaceholder: string
    chooseFile: string
    scan: string
    detect: string
    scanning: string
    staleHint: string
    playlistsGroup: string
    foundSummary: (usable: number, total: number) => string
    playlistColumn: string
    countColumn: string
    itemCount: (n: number) => string
    emptyItem: string
    emptyTitle: string
    emptyDescription: string
    refreshAria: string
    englishHint: string
    undoLabel: string
  }
  weather: {
    title: string
    description: string
    cardTitle: string
    testAria: string
    estimateTitle: string
    estimateDescription: string
    estimate: string
    estimating: string
    openMap: string
    coordinatesTitle: string
    coordinatesDescription: string
    clearLocation: string
    latitude: string
    longitude: string
    latitudePlaceholder: string
    longitudePlaceholder: string
    invalidLatitude: string
    invalidLongitude: string
    partialHint: string
    emptyHint: string
    validating: string
    connected: string
    connectedWithWeather: (weather: string) => string
    connectedUnknownWeather: string
    verifiedAt: (date: string) => string
    detected: (city: string | null) => string
    detectionFailed: (detail: string) => string
    saveAnyway: string
    configuredHint: string
    savedUnverified: string
    attribution: string
    undoSet: string
    undoClear: string
    weatherTypes: Record<WeatherType, string>
  }
  scenes: {
    title: string
    description: string
    tabs: { contextual: string; evergreen: string }
    emptyBanner: string
    search: string
    filterAll: string
    filterUnbound: (n: number) => string
    addScene: string
    addGroup: string
    customScene: string
    presetGroups: Record<Dimension | "time_activity", string>
    presetNames: Record<ScenePresetId, string>
    cueLabels: Record<Cue, string>
    presetAdded: (name: string) => string
    presetGroupAdded: (count: number) => string
    emptyTitle: string
    emptyDescription: string
    noMatch: string
    clearFilter: string
    playlistPlaceholder: string
    searchPlaylist: string
    noPlaylistMatch: string
    noPlaylistsWarning: string
    openWallpaper: string
    unboundHint: string
    unavailableHint: string
    nameLabel: string
    namePlaceholder: string
    nameRequired: string
    cuesRequired: string
    situationLabel: string
    undoAdd: (name: string) => string
    undoEdit: (name: string) => string
    undoRemove: (name: string) => string
    undoBind: (name: string) => string
    evergreen: {
      description: string
      add: string
      summary: (total: number, remaining: number) => string
      remainingLabel: (remaining: number) => string
      exceeds: (total: number) => string
      scaleTo100: string
      fullNotice: string
      emptyTitle: string
      emptyDescription: string
      playlistHeader: string
      shareHeader: string
      bindingRequired: string
      unavailablePlaylist: string
      invalidShare: string
      duplicatePlaylist: string
      undoAdd: string
      undoEdit: string
      undoRemove: string
      undoScale: string
    }
  }
  scheduling: {
    title: string
    description: string
    preferencesTitle: string
    preferencesDescription: string
    highPriority: string
    fallbackPriority: string
    addTier: string
    tierLabel: (n: number) => string
    unassignedLabel: string
    moveDimension: (name: string) => string
    moveToTier: (n: number) => string
    moveToNewTier: string
    moveToUnassigned: string
    moveTierLeft: (n: number) => string
    moveTierRight: (n: number) => string
    removeTier: (n: number) => string
    dimensionLabels: Record<Dimension, string>
    undoPreferences: string
    disturbanceTitle: string
    disturbanceLevel: string
    presetDescriptions: Record<DisturbancePreset, string>
    disturbanceLabels: Record<DisturbancePreset, string>
    timingSummary: (startup: number | null, idle: number | null, cycle: number | null) => string
    customTiming: string
    startupGrace: string
    idleBeforeSwitch: string
    cycleInterval: string
    seconds: string
    minutes: string
    nonNegative: string
    timingHints: {
      startupGrace: string
      idleBeforeSwitch: string
      cycleInterval: string
    }
    undoDisturbance: string
  }
  activity: {
    title: string
    description: string
    workTitle: string
    leisureTitle: string
    processLabel: string
    keywordLabel: string
    workProcessPlaceholder: string
    workKeywordPlaceholder: string
    leisureProcessPlaceholder: string
    leisureKeywordPlaceholder: string
    add: string
    duplicateHint: string
    conflictTitle: string
    conflictDescription: (items: string) => string
    importTitle: string
    importWork: string
    importLeisure: string
    alreadyImported: string
    imported: (added: number, skipped: number) => string
    packLabels: { development: string; office: string; social: string; multimedia: string }
    rulesHelpTitle: string
    recognitionHelp: string
    matchingHelp: string
    undoUpdate: string
  }
  errors: {
    generic: string
    profileAlreadyExists: string
    weatherValidationUnavailable: string
    networkReasons: Record<string, string>
    httpRateLimited: string
    httpForbidden: string
    httpServerError: string
    httpOther: (status: number) => string
    scanCodes: Record<string, string>
    issueCodes: Record<string, string>
    stages: { compile: string; persist: string }
  }
}

const zh: SettingsCopy = {
  appName: "Tunalo",
  windowTitle: "Tunalo 设置",
  nav: {
    groups: { app: "应用", connection: "连接", scheduling: "调度" },
    general: "常规",
    wallpaper: "Wallpaper Engine",
    weather: "天气与地点",
    scenes: "场景与播单",
    scheduling: "调度风格",
    activity: "活动识别",
    openMenu: "打开导航菜单",
    closeMenu: "关闭导航菜单",
  },
  status: {
    saved: "已保存",
    saving: "保存中…",
    undo: "撤销",
    redo: "重做",
    undone: (label) => `已撤销：${label}`,
    redone: (label) => `已重做：${label}`,
  },
  common: {
    cancel: "取消",
    done: "完成",
    retry: "重试",
    remove: "移除",
    edit: "编辑",
    clear: "清空",
    custom: "自定义",
    discardTitle: "放弃未保存的改动？",
    discardDescription: "当前仍有尚未修正或正在保存的设置，关闭窗口后这些改动将丢失。",
    keepEditing: "继续编辑",
    discardChanges: "放弃改动",
  },
  loading: { title: "正在载入设置…" },
  unavailable: {
    title: "无法连接到 Tunalo 服务",
    description: "请确认主程序仍在运行，然后重试。",
    retry: "重试",
  },
  gate: {
    title: "连接 Wallpaper Engine",
    description: "未能自动找到 wallpaper64.exe，请选择安装路径后即可进入 Tunalo。",
    start: "开始使用 Tunalo",
    starting: "正在初始化…",
  },
  onboarding: {
    stepOf: (current, total) => `${current} / ${total}`,
    skip: "跳过",
    next: "下一步",
    finish: "开始配置",
    steps: {
      scenes: {
        title: "绑定场景与播单",
        body: "添加情境场景或常驻播单，并绑定到 Wallpaper Engine 播单后，Tunalo 就会开始自动切换壁纸。",
      },
      weather: {
        title: "设置天气与地点",
        body: "推荐设置你所在的经纬度，以开启实时天气与本地日出日落时段感知，获得最佳调度体验。",
      },
      scheduling: {
        title: "调整调度风格",
        body: "用从左到右的水平优先级流调整天气、活动、时段与季节的响应顺序，也可微调防打扰节奏。",
      },
    },
  },
  general: {
    title: "常规",
    description: "语言、外观与系统启动选项。",
    groupTitle: "偏好",
    language: "语言",
    languageDescription: "设置界面与托盘菜单的显示语言。",
    appearance: "外观",
    appearanceDescription: "使用 Catppuccin 浅色与深色主题。",
    themeAuto: "跟随系统",
    themeLight: "浅色",
    themeDark: "深色",
    autostart: "开机启动",
    autostartDescription: "登录 Windows 时静默启动并驻留托盘。",
    desktopOnly: "请在 Tunalo 桌面窗口中修改开机启动。",
    loading: "正在读取…",
    saving: "正在保存…",
    loadError: "无法读取开机启动设置，请重试。",
    saveError: "开机启动设置未能保存，请重试。",
    undoLanguage: (lang) => (lang === "zh" ? "切换语言为中文" : "切换语言为英文"),
  },
  wallpaper: {
    title: "Wallpaper Engine",
    description: "指定可执行文件位置并扫描可用播单。",
    executableGroup: "可执行文件",
    pathLabel: "安装路径",
    pathDescription: "留空可自动检测 Steam 库中的 wallpaper64.exe。",
    pathPlaceholder: "自动检测，或选择 wallpaper64.exe",
    chooseFile: "选择文件",
    scan: "扫描",
    detect: "自动检测",
    scanning: "扫描中…",
    staleHint: "路径已变更，点击扫描以应用并刷新播单。",
    playlistsGroup: "播单列表",
    foundSummary: (usable, total) =>
      usable === total
        ? `共 ${total} 个可用播单`
        : `共 ${total} 个播单，${usable} 个可用（无壁纸的播单不可绑定）`,
    playlistColumn: "播单名称",
    countColumn: "壁纸数",
    itemCount: (n) => `${n} 张`,
    emptyItem: "无壁纸",
    emptyTitle: "未找到可用播单",
    emptyDescription: "请在 Wallpaper Engine 中创建包含壁纸的播单后重新扫描。",
    refreshAria: "重新扫描播单",
    englishHint: "播单名称建议使用英文字母与数字。",
    undoLabel: "修改 Wallpaper Engine 路径",
  },
  weather: {
    title: "天气与地点",
    description: "启用实时天气与本地日出日落时段感知。",
    cardTitle: "地点与连接",
    testAria: "测试天气连接",
    estimateTitle: "估算位置",
    estimateDescription: "按公网 IP 获取城市级坐标，也可在地图上查找后手动填入。",
    estimate: "估算经纬度",
    estimating: "估算中…",
    openMap: "打开地图",
    coordinatesTitle: "经纬度坐标",
    coordinatesDescription: "输入后失焦或按 Ctrl+S 自动验证并生效。",
    clearLocation: "清空坐标",
    latitude: "纬度",
    longitude: "经度",
    latitudePlaceholder: "-90 ~ 90",
    longitudePlaceholder: "-180 ~ 180",
    invalidLatitude: "纬度须在 -90 到 90 之间。",
    invalidLongitude: "经度须在 -180 到 180 之间。",
    partialHint: "请同时填写纬度与经度，或全部清空。",
    emptyHint: "尚未设置坐标。推荐填写以启用天气与本地日出日落感知。",
    validating: "正在测试连接…",
    connected: "天气连接正常",
    connectedWithWeather: (weather) => `天气连接正常 · 当前天气：${weather}`,
    connectedUnknownWeather: "天气连接正常 · 暂未识别当前天气",
    verifiedAt: (date) => `验证于 ${date}`,
    detected: (city) => (city ? `已填入 ${city} 预估坐标，正在验证…` : "已填入预估坐标，正在验证…"),
    detectionFailed: (detail) => `定位失败：${detail}`,
    saveAnyway: "仍先保存坐标",
    configuredHint: "已保存坐标，点击右上角可随时测试天气连接。",
    savedUnverified: "坐标已保存（暂未验证天气连接），可随时点击右上角重新测试。",
    attribution: "天气数据来自 Open-Meteo",
    undoSet: "更新天气坐标",
    undoClear: "清空天气坐标",
    weatherTypes: {
      clear: "晴",
      mainly_clear: "大部晴朗",
      partly_cloudy: "局部多云",
      overcast: "阴",
      fog: "雾",
      light_drizzle: "轻微毛毛雨",
      drizzle: "毛毛雨",
      dense_drizzle: "较强毛毛雨",
      light_freezing_drizzle: "轻微冻毛毛雨",
      dense_freezing_drizzle: "较强冻毛毛雨",
      light_rain: "小雨",
      rain: "中雨",
      heavy_rain: "大雨",
      light_freezing_rain: "小冻雨",
      heavy_freezing_rain: "大冻雨",
      light_snow: "小雪",
      snow: "中雪",
      heavy_snow: "大雪",
      snow_grains: "米雪",
      light_rain_shower: "小阵雨",
      rain_shower: "阵雨",
      violent_rain_shower: "强阵雨",
      light_snow_shower: "小阵雪",
      heavy_snow_shower: "大阵雪",
      thunderstorm: "雷暴",
      thunderstorm_with_hail: "雷暴伴冰雹",
      strong_thunderstorm: "强雷暴",
      strong_thunderstorm_with_hail: "强雷暴伴冰雹",
      unknown: "未识别",
    },
  },
  scenes: {
    title: "场景与播单",
    description: "为不同情境或常驻占比绑定 Wallpaper Engine 播单。",
    tabs: { contextual: "情境场景", evergreen: "常驻播单" },
    emptyBanner: "尚未绑定任何场景或常驻播单，调度器当前保持静默。",
    search: "搜索场景或播单",
    filterAll: "全部",
    filterUnbound: (n) => `待绑定 (${n})`,
    addScene: "添加场景",
    addGroup: "添加整组",
    customScene: "自定义场景…",
    presetGroups: {
      season: "季节",
      time: "时段",
      activity: "活动",
      weather: "天气",
      time_activity: "时段 × 活动",
    },
    presetNames: {
      spring: "春季",
      summer: "夏季",
      autumn: "秋季",
      winter: "冬季",
      dawn: "清晨",
      day: "日间",
      sunset: "黄昏",
      night: "夜晚",
      work: "工作",
      leisure: "休闲",
      clear: "晴空",
      cloudy: "多云",
      rain: "雨天",
      snow: "雪天",
      day_work: "日间工作",
      day_leisure: "日间休闲",
      night_work: "夜间工作",
      night_leisure: "夜间休闲",
    },
    cueLabels: {
      dawn: "清晨",
      day: "日间",
      sunset: "黄昏",
      night: "夜晚",
      work: "工作",
      leisure: "休闲",
      spring: "春季",
      summer: "夏季",
      autumn: "秋季",
      winter: "冬季",
      clear: "晴空",
      cloudy: "多云",
      rain: "雨",
      snow: "雪",
    },
    presetAdded: (name) => `已添加「${name}」，请选择播单`,
    presetGroupAdded: (count) => `已添加 ${count} 个场景`,
    emptyTitle: "还没有情境场景",
    emptyDescription: "从预设菜单快速添加季节、时段、天气或活动场景，也可以创建自定义场景。",
    noMatch: "没有匹配的场景",
    clearFilter: "清除筛选",
    playlistPlaceholder: "选择播单…",
    searchPlaylist: "输入名称筛选，回车选择…",
    noPlaylistMatch: "无匹配播单",
    noPlaylistsWarning: "未检测到包含壁纸的播单，请先前往 Wallpaper Engine 页面扫描。",
    openWallpaper: "前往扫描",
    unboundHint: "未绑定播单（暂未保存）",
    unavailableHint: "播单已不在扫描结果中",
    nameLabel: "场景名称",
    namePlaceholder: "例如：冬日雨雪",
    nameRequired: "请填写场景名称。",
    cuesRequired: "请至少选择一个情境线索。",
    situationLabel: "适用情境（同组内取或，跨组取且）",
    undoAdd: (name) => `添加场景「${name}」`,
    undoEdit: (name) => `编辑场景「${name}」`,
    undoRemove: (name) => `移除场景「${name}」`,
    undoBind: (name) => `绑定「${name}」播单`,
    evergreen: {
      description: "常驻播单不受天气、时段、季节或活动影响，始终按固定占比参与调度。",
      add: "添加常驻播单",
      summary: (total, remaining) => `常驻共占 ${total}%，其余 ${remaining}% 归情境调度`,
      remainingLabel: (remaining) => `情境 ${remaining}%`,
      exceeds: (total) => `常驻总占比为 ${total}%，超过 100%（修正后自动保存）。`,
      scaleTo100: "缩放到 100%",
      fullNotice: "常驻共占 100%，已配置的情境场景当前不会参与分配。",
      emptyTitle: "还没有常驻播单",
      emptyDescription: "将喜欢的播单设为常驻，保持固定出现比例。",
      playlistHeader: "播单",
      shareHeader: "固定占比",
      bindingRequired: "请选择播单",
      unavailablePlaylist: "播单不在扫描结果中",
      invalidShare: "需为 1–100 整数",
      duplicatePlaylist: "该播单已存在",
      undoAdd: "添加常驻播单",
      undoEdit: "调整常驻播单",
      undoRemove: "移除常驻播单",
      undoScale: "缩放常驻占比至 100%",
    },
  },
  scheduling: {
    title: "调度风格",
    description: "调整各维度响应优先级与防打扰节奏。",
    preferencesTitle: "情境偏好",
    preferencesDescription: "从左到右优先级依次降低；同一槽位内并列，靠后层级在余量中继续生效。",
    highPriority: "高优先级",
    fallbackPriority: "低优先级 / 兜底",
    addTier: "新建层级",
    tierLabel: (n) => `优先级 ${n}`,
    unassignedLabel: "未指定（最后兜底参与）",
    moveDimension: (name) => `调整「${name}」优先级`,
    moveToTier: (n) => `移至优先级 ${n}`,
    moveToNewTier: "移至新建层级",
    moveToUnassigned: "移至未指定",
    moveTierLeft: (n) => `左移优先级 ${n}`,
    moveTierRight: (n) => `右移优先级 ${n}`,
    removeTier: (n) => `删除优先级 ${n}`,
    dimensionLabels: { weather: "天气", activity: "活动", time: "时段", season: "季节" },
    undoPreferences: "调整情境偏好",
    disturbanceTitle: "防打扰与节奏",
    disturbanceLevel: "防打扰程度",
    presetDescriptions: {
      eager: "快速响应变化，适合喜欢频繁换壁纸。",
      responsive: "较短等待时间，兼顾及时与稳定。",
      balanced: "默认平衡，避免打扰的同时保持变化。",
      quiet: "减少切换频率，适合专注工作。",
      minimal: "仅在较长空闲后切换，最大限度保持安静。",
    },
    disturbanceLabels: {
      eager: "积极",
      responsive: "灵敏",
      balanced: "平衡",
      quiet: "安静",
      minimal: "最少打扰",
    },
    timingSummary: (startup, idle, cycle) =>
      `启动等待 ${startup ?? "—"} 秒 · 空闲等待 ${idle ?? "—"} 秒 · 基础轮换 ${cycle ?? "—"} 分钟`,
    customTiming: "自定义等待时间",
    startupGrace: "启动等待",
    idleBeforeSwitch: "空闲等待",
    cycleInterval: "基础轮换间隔",
    seconds: "秒",
    minutes: "分钟",
    nonNegative: "请输入不小于 0 的整数。",
    timingHints: {
      startupGrace: "调度器启动后允许首次切换的最短等待时间。",
      idleBeforeSwitch: "停止键鼠操作多久后才允许切换壁纸。",
      cycleInterval: "推荐变化小时按此间隔轮换；变化大时可提前切换。",
    },
    undoDisturbance: "调整防打扰设置",
  },
  activity: {
    title: "活动识别",
    description: "通过前台进程名与窗口标题关键词区分工作与休闲。",
    workTitle: "工作",
    leisureTitle: "休闲",
    processLabel: "进程名",
    keywordLabel: "窗口标题关键词",
    workProcessPlaceholder: "如 code.exe，回车添加",
    workKeywordPlaceholder: "如 Pull Request，回车添加",
    leisureProcessPlaceholder: "如 steam.exe，回车添加",
    leisureKeywordPlaceholder: "如 哔哩哔哩，回车添加",
    add: "添加",
    duplicateHint: "该规则已存在或与另一组冲突。",
    conflictTitle: "存在冲突规则",
    conflictDescription: (items) => `以下规则同时出现在工作与休闲中（修正后自动保存）：${items}`,
    importTitle: "快速导入应用组",
    importWork: "导入工作",
    importLeisure: "导入休闲",
    alreadyImported: "已导入",
    imported: (added, skipped) => `新增 ${added} 条规则，跳过 ${skipped} 条`,
    packLabels: { development: "开发工具", office: "办公工具", social: "社交沟通", multimedia: "多媒体" },
    rulesHelpTitle: "匹配规则说明",
    recognitionHelp: "窗口标题关键词优先于进程名。未命中任何规则时，当前活动保持中性。",
    matchingHelp: "进程名忽略大小写与末尾 .exe；窗口标题只需包含关键词（忽略大小写）。",
    undoUpdate: "修改活动识别规则",
  },
  errors: {
    generic: "操作未能完成，请重试。",
    profileAlreadyExists: "配置已存在，请关闭窗口后从托盘打开设置。",
    weatherValidationUnavailable: "无法完成天气连接测试。",
    networkReasons: {
      timeout: "连接超时，请检查网络或代理。",
      proxy_error: "代理连接失败，请检查系统代理设置。",
      tls_error: "安全连接失败，请检查网络、代理和系统时间。",
      connection_error: "无法建立连接，请检查网络或代理。",
      request_error: "网络请求失败。",
      invalid_json: "服务返回了无法解析的数据。",
      invalid_response: "服务返回的数据不完整。",
      provider_error: "定位服务拒绝了此次查询。",
    },
    httpRateLimited: "请求过于频繁，请稍后重试。",
    httpForbidden: "服务拒绝了请求，请检查网络或代理。",
    httpServerError: "服务端暂时出错，请稍后重试。",
    httpOther: (status) => `服务返回 HTTP ${status}。`,
    scanCodes: {
      wallpaper_engine_executable_not_found: "未找到 Wallpaper Engine 可执行文件。",
      wallpaper_engine_config_not_found: "未找到 Wallpaper Engine config.json，请先启动一次 Wallpaper Engine。",
      wallpaper_engine_config_read_failed: "无法读取 Wallpaper Engine 配置文件。",
      unexpected_wallpaper_engine_config_format: "Wallpaper Engine 配置文件格式无法识别。",
    },
    issueCodes: {
      weather_location_invalid: "Open-Meteo 无法使用这个坐标，请检查经纬度。",
      weather_api_quota_exceeded: "天气服务请求额度已用完，请稍后重试。",
    },
    stages: { compile: "配置编译", persist: "配置写入" },
  },
}

const en: SettingsCopy = {
  appName: "Tunalo",
  windowTitle: "Tunalo Settings",
  nav: {
    groups: { app: "App", connection: "Connections", scheduling: "Scheduling" },
    general: "General",
    wallpaper: "Wallpaper Engine",
    weather: "Weather & Location",
    scenes: "Scenes & Playlists",
    scheduling: "Scheduling",
    activity: "Activity",
    openMenu: "Open navigation menu",
    closeMenu: "Close navigation menu",
  },
  status: {
    saved: "Saved",
    saving: "Saving…",
    undo: "Undo",
    redo: "Redo",
    undone: (label) => `Undone: ${label}`,
    redone: (label) => `Redone: ${label}`,
  },
  common: {
    cancel: "Cancel",
    done: "Done",
    retry: "Retry",
    remove: "Remove",
    edit: "Edit",
    clear: "Clear",
    custom: "Custom",
    discardTitle: "Discard unsaved edits?",
    discardDescription: "Some changes have not been saved yet. Closing now will discard them.",
    keepEditing: "Keep editing",
    discardChanges: "Discard",
  },
  loading: { title: "Loading settings…" },
  unavailable: {
    title: "Tunalo is unavailable",
    description: "Make sure the main application is running, then try again.",
    retry: "Try again",
  },
  gate: {
    title: "Connect Wallpaper Engine",
    description: "We couldn't find wallpaper64.exe automatically. Pick its path to start using Tunalo.",
    start: "Start Tunalo",
    starting: "Starting…",
  },
  onboarding: {
    stepOf: (current, total) => `${current} / ${total}`,
    skip: "Skip",
    next: "Next",
    finish: "Get started",
    steps: {
      scenes: {
        title: "Assign scenes & playlists",
        body: "Add contextual scenes or evergreen playlists and link them to Wallpaper Engine playlists to begin automatic switching.",
      },
      weather: {
        title: "Set weather & location",
        body: "We recommend entering your coordinates to enable live weather and local sunrise/sunset scheduling for the best experience.",
      },
      scheduling: {
        title: "Tune scheduling",
        body: "Order weather, activity, time, and season from left to right to control priority, and adjust interruption timing.",
      },
    },
  },
  general: {
    title: "General",
    description: "Language, appearance, and startup preferences.",
    groupTitle: "Preferences",
    language: "Language",
    languageDescription: "Display language for this window and the tray menu.",
    appearance: "Appearance",
    appearanceDescription: "Uses Catppuccin Latte and Mocha themes.",
    themeAuto: "System",
    themeLight: "Light",
    themeDark: "Dark",
    autostart: "Launch at sign-in",
    autostartDescription: "Start silently in the tray when you sign in to Windows.",
    desktopOnly: "Open the Tunalo desktop window to change startup behavior.",
    loading: "Reading…",
    saving: "Saving…",
    loadError: "Couldn't read startup settings. Please try again.",
    saveError: "Couldn't save startup settings. Please try again.",
    undoLanguage: (lang) => (lang === "zh" ? "Switch language to Chinese" : "Switch language to English"),
  },
  wallpaper: {
    title: "Wallpaper Engine",
    description: "Locate the executable and scan usable playlists.",
    executableGroup: "Executable",
    pathLabel: "Executable path",
    pathDescription: "Leave blank to auto-detect wallpaper64.exe from Steam libraries.",
    pathPlaceholder: "Auto-detect, or choose wallpaper64.exe",
    chooseFile: "Browse",
    scan: "Scan",
    detect: "Auto-detect",
    scanning: "Scanning…",
    staleHint: "Path changed. Scan to apply and refresh playlists.",
    playlistsGroup: "Playlists",
    foundSummary: (usable, total) =>
      usable === total
        ? `${total} usable ${total === 1 ? "playlist" : "playlists"}`
        : `${usable} of ${total} usable (empty playlists cannot be assigned)`,
    playlistColumn: "Playlist",
    countColumn: "Wallpapers",
    itemCount: (n) => `${n}`,
    emptyItem: "Empty",
    emptyTitle: "No usable playlists found",
    emptyDescription: "Create a playlist containing wallpapers in Wallpaper Engine, then scan again.",
    refreshAria: "Rescan playlists",
    englishHint: "Prefer ASCII letters and digits in playlist names.",
    undoLabel: "Update Wallpaper Engine path",
  },
  weather: {
    title: "Weather & Location",
    description: "Enable live weather and local sunrise/sunset scheduling.",
    cardTitle: "Location & connection",
    testAria: "Test weather connection",
    estimateTitle: "Estimate location",
    estimateDescription: "Uses your public IP for city-level coordinates, or look them up on a map.",
    estimate: "Estimate",
    estimating: "Estimating…",
    openMap: "Open map",
    coordinatesTitle: "Coordinates",
    coordinatesDescription: "Blur an input or press Ctrl+S to validate and apply.",
    clearLocation: "Clear",
    latitude: "Latitude",
    longitude: "Longitude",
    latitudePlaceholder: "-90 to 90",
    longitudePlaceholder: "-180 to 180",
    invalidLatitude: "Latitude must be between -90 and 90.",
    invalidLongitude: "Longitude must be between -180 and 180.",
    partialHint: "Enter both latitude and longitude, or clear both.",
    emptyHint: "No coordinates set. Adding them enables weather and local sunrise/sunset scheduling.",
    validating: "Testing connection…",
    connected: "Weather connection active",
    connectedWithWeather: (weather) => `Connected · Current weather: ${weather}`,
    connectedUnknownWeather: "Connected · Current weather unrecognized",
    verifiedAt: (date) => `Verified ${date}`,
    detected: (city) => (city ? `Estimated ${city} — verifying…` : "Coordinates filled — verifying…"),
    detectionFailed: (detail) => `Location estimate failed: ${detail}`,
    saveAnyway: "Save coordinates anyway",
    configuredHint: "Coordinates saved. Use the test button above to verify the weather connection.",
    savedUnverified: "Coordinates saved without verification. Use the test button above to check anytime.",
    attribution: "Weather data by Open-Meteo",
    undoSet: "Update location",
    undoClear: "Clear location",
    weatherTypes: {
      clear: "Clear",
      mainly_clear: "Mainly clear",
      partly_cloudy: "Partly cloudy",
      overcast: "Overcast",
      fog: "Fog",
      light_drizzle: "Light drizzle",
      drizzle: "Drizzle",
      dense_drizzle: "Dense drizzle",
      light_freezing_drizzle: "Light freezing drizzle",
      dense_freezing_drizzle: "Dense freezing drizzle",
      light_rain: "Light rain",
      rain: "Moderate rain",
      heavy_rain: "Heavy rain",
      light_freezing_rain: "Light freezing rain",
      heavy_freezing_rain: "Heavy freezing rain",
      light_snow: "Light snow",
      snow: "Moderate snow",
      heavy_snow: "Heavy snow",
      snow_grains: "Snow grains",
      light_rain_shower: "Light rain showers",
      rain_shower: "Rain showers",
      violent_rain_shower: "Violent rain showers",
      light_snow_shower: "Light snow showers",
      heavy_snow_shower: "Heavy snow showers",
      thunderstorm: "Thunderstorm",
      thunderstorm_with_hail: "Thunderstorm with hail",
      strong_thunderstorm: "Strong thunderstorm",
      strong_thunderstorm_with_hail: "Strong thunderstorm with hail",
      unknown: "Unrecognized",
    },
  },
  scenes: {
    title: "Scenes & Playlists",
    description: "Assign Wallpaper Engine playlists to contextual scenes or evergreen shares.",
    tabs: { contextual: "Contextual", evergreen: "Evergreen" },
    emptyBanner: "No scenes or evergreen playlists are assigned yet; the scheduler will stay idle.",
    search: "Search scenes or playlists",
    filterAll: "All",
    filterUnbound: (n) => `Unbound (${n})`,
    addScene: "Add scene",
    addGroup: "Add all in group",
    customScene: "Custom scene…",
    presetGroups: {
      season: "Season",
      time: "Time of day",
      activity: "Activity",
      weather: "Weather",
      time_activity: "Time × activity",
    },
    presetNames: {
      spring: "Spring",
      summer: "Summer",
      autumn: "Autumn",
      winter: "Winter",
      dawn: "Dawn",
      day: "Daytime",
      sunset: "Sunset",
      night: "Night",
      work: "Work",
      leisure: "Leisure",
      clear: "Clear skies",
      cloudy: "Cloudy",
      rain: "Rain",
      snow: "Snow",
      day_work: "Daytime work",
      day_leisure: "Daytime leisure",
      night_work: "Nighttime work",
      night_leisure: "Nighttime leisure",
    },
    cueLabels: {
      dawn: "Dawn",
      day: "Day",
      sunset: "Sunset",
      night: "Night",
      work: "Work",
      leisure: "Leisure",
      spring: "Spring",
      summer: "Summer",
      autumn: "Autumn",
      winter: "Winter",
      clear: "Clear",
      cloudy: "Cloudy",
      rain: "Rain",
      snow: "Snow",
    },
    presetAdded: (name) => `Added "${name}" — assign a playlist`,
    presetGroupAdded: (count) => `Added ${count} scenes`,
    emptyTitle: "No contextual scenes yet",
    emptyDescription: "Quickly add presets for seasons, times, weather, or activities, or create a custom scene.",
    noMatch: "No matching scenes",
    clearFilter: "Clear filter",
    playlistPlaceholder: "Select playlist…",
    searchPlaylist: "Type to filter, Enter to pick…",
    noPlaylistMatch: "No matches",
    noPlaylistsWarning: "No usable playlists found. Scan Wallpaper Engine first.",
    openWallpaper: "Go to scan",
    unboundHint: "Unbound (staged locally)",
    unavailableHint: "Missing from latest scan",
    nameLabel: "Scene name",
    namePlaceholder: "e.g. Winter rain or snow",
    nameRequired: "Enter a scene name.",
    cuesRequired: "Select at least one cue.",
    situationLabel: "Situation (OR within group, AND across groups)",
    undoAdd: (name) => `Add scene "${name}"`,
    undoEdit: (name) => `Edit scene "${name}"`,
    undoRemove: (name) => `Remove scene "${name}"`,
    undoBind: (name) => `Assign "${name}" playlist`,
    evergreen: {
      description: "Evergreen playlists ignore weather, time, season, and activity, keeping a fixed share.",
      add: "Add evergreen",
      summary: (total, remaining) => `${total}% evergreen · ${remaining}% contextual`,
      remainingLabel: (remaining) => `Contextual ${remaining}%`,
      exceeds: (total) => `Total share is ${total}% (cannot exceed 100%).`,
      scaleTo100: "Scale to 100%",
      fullNotice: "Evergreen playlists use 100%, so contextual scenes will not be selected right now.",
      emptyTitle: "No evergreen playlists yet",
      emptyDescription: "Keep favorite playlists in constant rotation with a fixed share.",
      playlistHeader: "Playlist",
      shareHeader: "Share",
      bindingRequired: "Choose a playlist",
      unavailablePlaylist: "Missing from scan",
      invalidShare: "1–100 integer",
      duplicatePlaylist: "Already added",
      undoAdd: "Add evergreen playlist",
      undoEdit: "Update evergreen playlist",
      undoRemove: "Remove evergreen playlist",
      undoScale: "Scale evergreen shares to 100%",
    },
  },
  scheduling: {
    title: "Scheduling",
    description: "Control dimension priorities and interruption pacing.",
    preferencesTitle: "Context priorities",
    preferencesDescription: "Priority decreases from left to right. Dimensions in one slot share equal weight.",
    highPriority: "Higher priority",
    fallbackPriority: "Lower / fallback",
    addTier: "New tier",
    tierLabel: (n) => `Priority ${n}`,
    unassignedLabel: "Unassigned (fallback)",
    moveDimension: (name) => `Move "${name}"`,
    moveToTier: (n) => `Move to priority ${n}`,
    moveToNewTier: "Move to new tier",
    moveToUnassigned: "Move to unassigned",
    moveTierLeft: (n) => `Move priority ${n} left`,
    moveTierRight: (n) => `Move priority ${n} right`,
    removeTier: (n) => `Remove priority ${n}`,
    dimensionLabels: { weather: "Weather", activity: "Activity", time: "Time", season: "Season" },
    undoPreferences: "Update context priorities",
    disturbanceTitle: "Interruption & pacing",
    disturbanceLevel: "Interruption level",
    presetDescriptions: {
      eager: "Reacts quickly with frequent wallpaper changes.",
      responsive: "Short waits for timely yet calm transitions.",
      balanced: "Balances responsiveness with quiet desktop time.",
      quiet: "Switches sparingly while you focus.",
      minimal: "Waits longest between changes to minimize distractions.",
    },
    disturbanceLabels: {
      eager: "Eager",
      responsive: "Responsive",
      balanced: "Balanced",
      quiet: "Quiet",
      minimal: "Minimal",
    },
    timingSummary: (startup, idle, cycle) =>
      `Startup ${startup ?? "—"} s · Idle ${idle ?? "—"} s · Rotation ${cycle ?? "—"} min`,
    customTiming: "Custom timing",
    startupGrace: "Startup wait",
    idleBeforeSwitch: "Idle wait",
    cycleInterval: "Rotation interval",
    seconds: "s",
    minutes: "min",
    nonNegative: "Enter a whole number ≥ 0.",
    timingHints: {
      startupGrace: "Minimum delay after launch before the first switch attempt.",
      idleBeforeSwitch: "How long keyboard/mouse must stay idle before switching.",
      cycleInterval: "Baseline rotation when recommendations barely change.",
    },
    undoDisturbance: "Update interruption timing",
  },
  activity: {
    title: "Activity",
    description: "Recognize work and leisure from foreground processes and window titles.",
    workTitle: "Work",
    leisureTitle: "Leisure",
    processLabel: "Process names",
    keywordLabel: "Window title keywords",
    workProcessPlaceholder: "e.g. code.exe, Enter to add",
    workKeywordPlaceholder: "e.g. Pull Request, Enter to add",
    leisureProcessPlaceholder: "e.g. steam.exe, Enter to add",
    leisureKeywordPlaceholder: "e.g. YouTube, Enter to add",
    add: "Add",
    duplicateHint: "Already added or conflicts with the other group.",
    conflictTitle: "Conflicting rules",
    conflictDescription: (items) => `Present in both work and leisure (fix to save): ${items}`,
    importTitle: "Quick-import app groups",
    importWork: "Add to work",
    importLeisure: "Add to leisure",
    alreadyImported: "Imported",
    imported: (added, skipped) => `Added ${added}, skipped ${skipped}`,
    packLabels: { development: "Developer tools", office: "Office tools", social: "Social", multimedia: "Multimedia" },
    rulesHelpTitle: "How matching works",
    recognitionHelp: "Window title keywords take precedence over process names. Unmatched windows remain neutral.",
    matchingHelp: "Processes match exactly (ignoring case and trailing .exe); titles use substring matching.",
    undoUpdate: "Update activity rules",
  },
  errors: {
    generic: "Action failed. Please try again.",
    profileAlreadyExists: "Configuration already exists. Reopen Settings from the tray.",
    weatherValidationUnavailable: "Weather connection test failed.",
    networkReasons: {
      timeout: "Connection timed out. Check your network or proxy.",
      proxy_error: "Proxy connection failed. Check your system proxy settings.",
      tls_error: "TLS handshake failed. Check network, proxy, and system clock.",
      connection_error: "Couldn't reach the server. Check your network or proxy.",
      request_error: "Network request failed.",
      invalid_json: "Unreadable response from service.",
      invalid_response: "Incomplete response from service.",
      provider_error: "Location service rejected the request.",
    },
    httpRateLimited: "Rate limit reached. Try again later.",
    httpForbidden: "Request denied. Check your network or proxy.",
    httpServerError: "Service temporarily unavailable.",
    httpOther: (status) => `HTTP ${status}.`,
    scanCodes: {
      wallpaper_engine_executable_not_found: "wallpaper64.exe not found.",
      wallpaper_engine_config_not_found: "Wallpaper Engine config.json not found. Launch Wallpaper Engine once first.",
      wallpaper_engine_config_read_failed: "Couldn't read Wallpaper Engine config.json.",
      unexpected_wallpaper_engine_config_format: "Unrecognized Wallpaper Engine config format.",
    },
    issueCodes: {
      weather_location_invalid: "Open-Meteo rejected these coordinates.",
      weather_api_quota_exceeded: "Weather API quota reached. Try again later.",
    },
    stages: { compile: "Compile", persist: "Persist" },
  },
}

export const SETTINGS_COPY: Record<Locale, SettingsCopy> = { zh, en }

export function formatSituationSummary(situation: SceneSituation, locale: Locale): string {
  const labels = SETTINGS_COPY[locale].scenes.cueLabels
  const groups = SCENE_DIMENSIONS.map((dimension) => situation[dimension] ?? [])
    .filter((cues) => cues.length > 0)
    .map((cues) => cues.map((cue) => labels[cue]).join(locale === "zh" ? "或" : " / "))
  return groups.join(" · ")
}

export function formatList(items: string[], locale: Locale): string {
  return items.join(locale === "zh" ? "、" : ", ")
}
