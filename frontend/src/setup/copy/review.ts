const zh = {
  title: "查看配置草稿",
  description: "",
  missingTitle: "配置项缺失",
  missingDescription: "保存配置前需完成以下配置项。",
  wallpaper: "Wallpaper Engine 路径",
  weather: "本次草稿的天气测试",
  location: "经纬度",
  scenes: "场景绑定",
  evergreen: "常驻播单",
  response: "情境偏好",
  disturbance: "防打扰程度",
  activity: "活动识别规则",
  weatherUntested: "当前坐标尚未手动测试连接",
  testedAt: (date: string) => `测试时间：${date}`,
  sceneCount: (bound: number, pending: number, unavailable: number) =>
    bound + pending + unavailable === 0
      ? "尚未添加场景"
      : `已绑定 ${bound} 个，待绑定 ${pending} 个${unavailable ? `，${unavailable} 个绑定失效` : ""}`,
  evergreenCount: (count: number, totalPercent: number, pending: number, unavailable: number) =>
    count === 0
      ? "未添加常驻播单"
      : `共 ${count} 个，合计 ${totalPercent}%，其余 ${Math.max(0, 100 - totalPercent)}% 归情境调度${pending ? `，${pending} 个待绑定` : ""}${unavailable ? `，${unavailable} 个绑定失效` : ""}`,
  evergreenChangeLabel: (playlist: string) => `常驻 · ${playlist}`,
  evergreenFullTitle: "常驻播单共占 100%",
  evergreenFullDescription: "常驻共占 100%，已配置的情境场景暂不会参与分配，确定要继续吗？",
  continueSave: "确定继续",
  unavailableBinding: "绑定失效",
  changesTitle: "本次修改",
  noChanges: "所有修改已保存。",
  pendingInputNotice: "活动识别中有尚未添加的文字，处理后才会保存。",
  currentDetails: "查看当前草稿全部设置",
  edit: "修改",
  disabled: "未启用",
  awaitingPlaylist: "待绑定播放列表",
  activityCount: (windows: number, processes: number) =>
    `窗口名规则 ${windows} 条，进程名规则 ${processes} 条`,
  coordinates: (latitude: number, longitude: number) => `纬度 ${latitude}，经度 ${longitude}`,
  create: "完成设置",
  creating: "正在创建",
  save: "保存并应用",
  saving: "正在保存",
  success: "已保存并生效",
  setupSuccess: "设置已完成，正在启动调度器。",
};

const en = {
  title: "Review and save",
  description: "",
  missingTitle: "Needed before saving",
  missingDescription: "Complete these settings in any order.",
  wallpaper: "Wallpaper Engine path",
  weather: "Weather test for this draft",
  location: "Location",
  scenes: "Scene assignments",
  evergreen: "Evergreen playlists",
  response: "Context preferences",
  disturbance: "Interruption level",
  activity: "Activity rules",
  weatherUntested: "Connection not tested manually for these coordinates",
  testedAt: (date: string) => `Tested: ${date}`,
  sceneCount: (bound: number, pending: number, unavailable: number) =>
    bound + pending + unavailable === 0
      ? "No scenes added"
      : `${bound} assigned, ${pending} awaiting playlists${unavailable ? `, ${unavailable} unavailable ${unavailable === 1 ? "binding" : "bindings"}` : ""}`,
  evergreenCount: (count: number, totalPercent: number, pending: number, unavailable: number) =>
    count === 0
      ? "No evergreen playlists"
      : `${count} total, ${totalPercent}% fixed share (${Math.max(0, 100 - totalPercent)}% contextual)${pending ? `, ${pending} awaiting playlists` : ""}${unavailable ? `, ${unavailable} unavailable ${unavailable === 1 ? "binding" : "bindings"}` : ""}`,
  evergreenChangeLabel: (playlist: string) => `Evergreen · ${playlist}`,
  evergreenFullTitle: "Evergreen playlists use 100%",
  evergreenFullDescription: "Evergreen playlists use 100%, so your contextual scenes will not be selected right now. Continue anyway?",
  continueSave: "Continue",
  unavailableBinding: "Unavailable binding",
  changesTitle: "Changes to apply",
  noChanges: "All changes saved.",
  pendingInputNotice: "Activity rules still have text waiting to be added; handle it before saving.",
  currentDetails: "Review all draft settings",
  edit: "Edit",
  disabled: "Disabled",
  awaitingPlaylist: "Playlist needed",
  activityCount: (windows: number, processes: number) =>
    `${windows} window rules, ${processes} process names`,
  coordinates: (latitude: number, longitude: number) => `Latitude ${latitude}, longitude ${longitude}`,
  create: "Finish setup",
  creating: "Creating",
  save: "Save and apply",
  saving: "Saving",
  success: "Saved and applied",
  setupSuccess: "Setup is complete. Starting the scheduler.",
};

export const REVIEW_COPY = { zh, en };
