# 更新日志

本文件记录插件各版本的改动。版本号与 `metadata.yaml` 保持一致。
（v7.9.9 → v7.10.0：按本仓库约定 Z 到 10 进位为 Y+1，不出现 v7.9.10。）
（v7.10.10 → v7.11.0：同上进位规则，Z 到 10 进位为 Y+1。）

## v8.17.0（Vue 控制台服务商配置改为可搜索下拉：补齐 `_special: select_provider`）

**现象**：自定义控制台「插件配置」页里，「指定用于『理解指令并调用工具』的大模型」（`llm_model`）和「LLM 翻译用模型」（`translate_llm_model`）都是纯文本输入框，用户要自己记住并手抄 AstrBot 里的 provider id，填错也不会有提示。AstrBot 原生配置面板支持 schema 里的 `_special: "select_provider"` 自动列服务商，但 Vue 控制台没实现这个分支。

**根因**：`webui-src/src/components/ConfigField.vue` 只按 `type` / `options` / `editor` 渲染，完全忽略 `_special`；后端 `webui_api.py` 与独立 WebUI 通道也没有暴露 AstrBot 已加载 LLM 服务商列表的接口。

**修复**：
- `webui_api.py`：新增模块级 `collect_llm_providers(plugin)`，从 `context.get_all_providers()` 取对话 LLM 服务商，返回 `{id, model, type}`（`id` 即 `llm_generate(chat_provider_id=...)` 所需值），异常时安全返回空列表；新增 `WebUIApi.get_providers()` 并注册 `GET /providers` 路由。
- `standalone_webui.py`：独立 WebUI 通道同步 `/providers` GET 分发，复用 `webui_api.collect_llm_providers`，两通道同口径。
- `webui-src/src/components/ConfigField.vue`：识别 `field._special === "select_provider"`，渲染 `n-select`（`filterable` + `tag` + `clearable`），选项来自 `/providers`，显示为 `provider_id · model`；首项「（留空：使用 AstrBot 默认对话模型）」；当前配置值若不在服务商列表（服务商被改名/删除）也会保留为一个选项，避免打开配置页即被静默清空；列表读取失败时允许手动输入 provider id 并显示错误提示。该分支同时覆盖 `llm_model` 与 `translate_llm_model`。
- **排查结论（llm_model 作用范围）**：配置 `llm_model` **不会**让日常聊天改走该模型。聊天说「画一张xx」仍由 AstrBot 默认对话模型（或会话级模型覆盖）处理并由它决定是否调用 `comfyui_draw`；`llm_model` 只在工具参数空洞时作为参数提取兜底（`_llm_extract_args`）：第三方插件带 `source` 调用且未传 prompt、以及 `comfyui_gallery` search 模式未传 keyword 时才会调用它；普通 LLM 工具调用缺 prompt 会被拒绝并要求模型补齐重试，不会自动改走指定模型。若要让对话本身使用另一个模型，需在 AstrBot 的默认对话模型或会话模型覆盖里设置。
- `compileall`、前端构建与相关自检通过。

## v8.16.9（让 LLM 主动写负面提示词：docstring / SKILL 口径从「可选、你不用管」改为「必须写」）

**现象**：出图时 LLM 调 `comfyui_draw` 从不传 `negative_prompt`，大图详情负面词为空。问它原因，答「工作流默认带负面词、不传就自动套用，所以没写」。

**根因**：问题在给 LLM 看的提示词措辞，不在出图链路。全仓库没有任何一处要求 LLM 主动写负向：`comfyui_draw` / `comfyui_img2img` 的 docstring 四处参数行都写 `negative_prompt: 负向提示词，可选，不填则留空`，正文还写「用户没给负向时插件会照常套用默认负面词，你不用管」「负向未传时 NAI 会自动套用插件已启用的负向模板」；`SKILL.md` 只有一句「负向提示词同样遵循语言规则」。LLM 完全照说明书办事，所以每次都不写。（`_llm_extract_args` 那两处「可选」是「从用户原话抽参数」的 schema，不是生成指引，保持不动。）

**修复**：
- `main.py`：`comfyui_draw` / `comfyui_img2img` 的 docstring 改为「负面提示词必须主动写」——标签系给英文负向 tag 串（worst quality / low quality / bad anatomy…），多人加畸形抑制词（twins / fused characters…），自然语言系 CFG=1 底模（flux/qwen/z-image/krea）可留空；仅用户原样贴参数块时逐字照抄。参数行从「可选，不填则留空」改为「默认要写，别留空」；删掉「你不用管 / 插件会套用 / NAI 自动套模板」三处代劳暗示。
- `skills/comfyui-draw/SKILL.md`：把「负向提示词同样遵循语言规则」扩成完整的「必须主动写」规范（同上分风格举例）。
- `tests/test_negative_prompt_guidance.py` 新增：AST 抽两个工具 docstring + 读 SKILL.md，守卫新口径、防止回退到「可选 / 插件代劳」。
- `tests/test_llm_tool_docstrings.py` 通过（schema 仍可解析，参数数不变）；`compileall`、两个守卫测试通过。

## v8.16.8（纠正 v8.16.7：负向为空应沿用工作流自带词，而非套平台负面词模板）

**现象**：v8.16.7 发布的「套用平台负面词模板」兜底方向错了——那个模板是 NAI/OpenAI 平台链路的配置，与 ComfyUI 出图无关。用户指出真正的需求：**没传负向时应该沿用基础工作流 JSON 里写死的负向词**（如节点 4 的 `worst quality, low quality...`），而不是拿平台模板去覆盖。

**根因**：v8.16.7 误判了问题性质。真实情况是——ComfyUI 链路的负向注入只在 `if negative:` 时覆盖节点（`main.py:9754`），`negative` 为空时**根本不写节点**，工作流 JSON 里写死的负向词会原样保留并送进 ComfyUI，出图其实**已经用上了**。用户之所以觉得「没用上」，是因为摘要、图库归档（`main.py:10837`）、大图详情（`image_store.py:1317`）记的都是 `negative` 变量（空串），显示层没读到 JSON 里的真实值。v8.16.7 用平台模板覆盖，不但没修好显示，还会在用户真传了空负向时把无关的平台词塞进节点、污染出图。

**修复**：
- `main.py`：撤掉 v8.16.7 的 `enabled_negative_text()` 覆盖。改在工作流 JSON 加载完成之后，若 `negative` 仍为空，从负向节点（`wf.negative_node.negative_field`）把写死的词**读回** `negative` 变量，让摘要/归档/大图详情显示真实值，与出图一致；边界：工作流固定负向 `default_negative` 优先于 JSON 原值、正负共用写入点时跳过（避免把正向词读成负向）。
- `main.py` 修正 `comfyui_draw` 的 docstring：把误导性的「插件会照常套用平台/插件里启用的默认负面词」改为「插件会沿用当前工作流自带的负向词（JSON 里写死的）」，避免 LLM 再拿旧文案当不传负向的理由。
- `tests/test_default_negative_fallback.py` 改为守卫新逻辑：读回发生在 JSON 加载之后、正负共节点跳过、固定负向优先。
- `compileall` 通过。

## v8.16.7（ComfyUI 链路不套默认负面词，LLM 不传负向就全空）

> ⚠️ 本版兜底方向有误（套用了 NAI 平台的负面词模板），已在 v8.16.8 纠正为「沿用工作流自带负向词」。保留条目仅作发布历史。

**现象**：出图摘要 / 图库归档 / 大图右侧详情里「负面提示词」一直是空的。问 LLM 为啥不写负向，它答「动漫串默认带负面提示词，不传就自动套用，所以这次没写」——但事实是负向压根没传也没套。用户观察到用 danbooru 标签时偶尔有负面词、用自然语言时必空，误以为是提示词风格差异。

**根因**：插件 `comfyui_draw` 的 docstring 明确告诉 LLM「用户没给负向时，插件会照常套用平台/插件里启用的默认负面词，你不用管」（`main.py:17511`），LLM 照抄这句当作不传负向的理由。但这个「自动套用默认负面词」的兜底**只存在于 NAI/OpenAI 平台链路**（`_do_draw_nai_style`，`main.py:8046-8065` 的 `default_negative` / `enabled_negative_text()`），ComfyUI 主链路 `_do_draw` 根本没有。ComfyUI 链路此前负向只有两个来源：调用方传的 `negative_prompt`、工作流配置里的 `default_negative`；两者都空时 `if negative:`（`main.py:9742`）整段跳过写入，于是负向节点保持 JSON 原值、归档记空串（`main.py:10837`）、图库详情读空字段（`image_store.py:1317`），四处全空。所谓「标签时有负面词」只是那一轮 LLM 恰好自己写了 `negative_prompt`，与插件无关（CHANGELOG v8.13.x 已记过同类现象）。

**修复**：
- `main.py`：ComfyUI 链路在工作流固定负向之后、加载工作流 JSON 之前补齐兜底——`negative` 仍为空时套用平台「负面词模板」里启用的条目（`self._platform_store().enabled_negative_text()`），优先级为「调用方显式 > 工作流固定 > 启用模板」，与平台链路同口径；套用后打印 `【负面词】` 日志。未启用任何模板时保持空，不强行塞词。
- docstring 那句承诺由此变为事实，无需改文案；LLM 继续不传负向也会自动套用。
- `compileall` 通过。

## v8.16.6（新版图生图工作流被 LLM 工具误标成「仅文生图」）

**现象**：用户让 bot 用「qw21t图生图」做图生图（WebUI 卡片上明确标着「图生图 / 多参 / v7」），bot 却回「这个工作流标记的是 [仅文生图]，不支持图生图……要不要我用「动漫图生图」帮你试」，直接放弃了用户指定的工作流。

**根因**：`main.py` 的 `llm_workflows`（`comfyui_workflows` 工具实现）判断能否图生图时只看出图工作流配置里的 `image_node`。这个字段是旧版条目的写法；v7 条目只有 `base_id`，图生图能力在基础工作流解析注记 `roles.kind == "img2img"` 里。WebUI 的 `wfIsImg2Img()` 早在 v7.7.22 就按 `base_id → roles.kind` 判断，但后端工具没同步，于是所有新版图生图工作流在 LLM 眼里都是 `[仅文生图]`。同一套只看 `image_node` 的判断还存在于 `llm_draw` 与 `_resolve_workflow_for` 的 per-item 工作流决策里，会把用户点名的新版图生图工作流悄悄替换成默认图生图工作流。

**修复**：
- `main.py` 新增 `_wf_supports_img2img(wf)`：旧版看 `image_node`，新版按 `base_id` 读基础工作流注记（`roles.kind == "img2img"` 或 `roles.image_node` 非空），读库失败安全降级为 False；与 WebUI 展示口径一致。
- `llm_workflows` / `llm_draw` 主判定 / `_resolve_workflow_for` 三处统一改用该助手，`comfyui_workflows` 现在会给新版图生图工作流打上 `[支持图生图]`；LLM 点名这类工作流时不再被回退成默认工作流。
- `tests/test_workflow_v7.py` 新增第 26 组守卫：AST 抽出助手单测旧版节点 / v7 img2img / v7 t2i / 缺记录 / 读库异常 / 空输入，并静态守卫三个调用点真的接了新助手；`compileall` 通过。

## v8.16.5（在线生图：AVIF 成品在会话成果条与中心画布不显示）

**现象**：在线生图工作台生成 AVIF 后，「本次会话」缩略图条和中心画布空白；点「大图」和右栏「最近成品」却能正常看到同一张图。

**根因**：v8.14.9 为绕开 QQ 的 `highway upload error_code=921`，把 `external=True` 的产出路径从归档原图改成了发送副本——AVIF 会先在 `temp/` 转成 PNG。Studio 用 `_sha256_of()` 对产出路径算 `sha`，拿到的是临时 PNG 的内容摘要；图库 `images` 表里登记的仍是原始 AVIF 的 `sha`。于是 `ResultPanel.vue` 与中心画布凭这个错位的 `sha` 请求 `fetchThumb()` / `gallery/thumb`，后端 `path_of()` 查不到记录；大图与「最近成品」走图库记录的 `sha`，所以不受影响。ComfyUI 主链路与第三方平台链路各有产出点，平台链路在归档前、后各转换一次，都会踩到。

**修复**：
- `main.py` 新增 `_is_studio_draw(source)`；三处 `external` 产出点（ComfyUI 一处、平台链路两处）统一按 `SOURCE_WEBUI_STUDIO` 守卫：Studio 只取图、不发图，直接回传归档原图路径，不再生成无用的临时 PNG；其它外部插件继续拿可发送副本，QQ 的 AVIF 转码兼容不变。
- `docs/TODO-在线生图.md` 补记这条契约，避免以后给 `external` 增加统一转换时再割裂 Studio 的 `sha`。
- `tests/test_avif_sendable.py` 增加 `_is_studio_draw` 守卫与三处产出点计数；`compileall`、AVIF / 跨插件 / 配置分组 / 静态守卫自检全部通过。

## v8.16.4（文件信息小报告补格式与放大倍率，去掉「已保存」措辞）

**反馈**：用户看到「已保存：3328×4864、566.5 KB，耗时 43.2 秒，落盘于 …」，觉得"已保存"不合适，并希望报告里带上文件格式与放大倍率。

**口径**：
- `main.py` 的 `_DRAW_DONE_HINTS` 全部改为中性开头（「出图完成」「完成」「这张图」「给你」「好了」），删掉"已保存 / 保存于 / 落盘于 / 文件时间"这类与用户感知无关的措辞。
- `_draw_report_text()` 新增 `{fmt}` 与 `{scale}`：格式取归档文件的真实后缀（与结果卡「格式」同源，不把 avif→png/webp 的发送副本混进来）；放大倍率按「实际输出尺寸 ÷ 请求尺寸」的两轴较大值计算，未放大写 `1.0×`，读不到写 `—`，不猜放大模型名。
- `tests/test_at_and_suppress.py` 新增文案守卫：3328×4864 / 1664×2432 对应 `2.0×` / `1.0×`，WEBP 格式透传，且随机话术里不再出现旧措辞。

## v8.16.3（修「开启出图完成后输出文件信息却什么都不出现」）

**现象**：设置里打开 `show_draw_report`（"出图完成后输出文件信息"）后，用户收不到尺寸/大小/耗时/时间的信息。

**根因**：v7.3.0 起结果信息改由「出图完成结果卡」承担，文字小报告被默认让位。代码在合并分支里加了 `and not self._card_would_send(event, "done")`：默认结果卡开启时报告直接不生成；私聊 + `scope=group` 时卡片也不发，于是两头落空。另外整段逻辑包在 `image_caption.enabled` 里，关掉图文消息后开关同样失效；第三方平台链路压根没读这个开关。

**修复**：
- `main.py` 新增 `_draw_report_plan()`：开关打开后必产出文件信息——图文消息开启且 `merge_draw_report=true` 就并入图片那条，否则单独发一条；两条链路（ComfyUI 主链路 + 第三方平台）统一调用。
- 结果卡给已输出的文件信息让位：主链路与平台链路都在报告已并入/已单独发送时跳过结果卡，避免同一信息出现两次。`bump_today` 不受影响。
- 外部插件调用（external）仍由调用方自己发图，本插件不代发报告；NSFW 拦截时不输出报告。
- `_conf_schema.json` 的两处提示改为与真实行为一致（开启后一定输出；结果卡自动让位）。
- `tests/test_at_and_suppress.py` 新增守卫：开关关闭/并入/单独/图文消息关闭四种口径，以及两条链路都已接线。

## v8.16.2（avif 转码方案可选 webp，质量百分比默认 99）

**需求**：此前 avif 为发 QQ 只能恒定转 png，体积偏大；希望设置里能选 webp，并给一个质量百分比（默认 99%）。

**口径**：
- 新增 `avif_convert_format`（`png` / `webp`，默认仍为 `png`，保持既有行为）与 `avif_webp_quality`（1-100，默认 `99`），放在 WebUI「消息与回执」分区，紧跟 `convert_webp_to_png`。
- `_sendable_image_path()` 增加 `target_format` / `webp_quality`：avif 按目标格式写 `.png` 或 `.webp`，webp 目标调 Pillow `save(..., "WEBP", quality=...)`；非法目标回退 png，质量越界夹到 1-100，转换失败仍回退原图不中断发图。
- `convert_webp_to_png` 保持旧语义（webp→png），不受新目标格式影响，`_avif_convert_options()` 只服务 avif；图库归档与图生图兜底仍保留原始 avif。
- v8.16.1 的发后即删逻辑沿用，不再按扩展名写死 png——登记与清理按实际生成的路径走，webp 副本同样发完即删。
- `tests/test_avif_sendable.py` 增加 webp 目标、质量透传（88 / 默认 99）、非法目标回退与旧 webp→png 开关守卫；配置分组守卫通过。

## v8.16.1（avif 转出的 png 发完就删，不再堆在 temp 里等 24 小时）

**现象**：v8.14.9 起 avif 会在发送前转成 png 副本，但这些副本没有任何即时清理逻辑——它们和 ComfyUI 下载中转一起躺在 `temp/`，只能等 `keep_temp_hours`（默认 24 小时）到期才被 `_cleanup_temp()` 扫掉。用户希望发完即删。

**根因**：副本生成在 `_sendable_image_path()`，而发送分散在两条链路：① 插件直接 `event.send()` 的消息链；② `yield event.chain_result()` / `event.chain_result()` 交给框架 respond.stage 发送。插件此前没有任何「发送完成」回调，也就无从在正确时机删文件；若在构造 Image 组件时就删，适配器还没读完文件，图会发丢。

**修复**：
- `main.py`：新增模块级 `_release_generated_images(chain, tracked)`——只删除「已登记为转码副本」且「确实出现在本次消息链 Image 组件里」的路径；原 avif 归档、其它 temp 文件、仍在编排中的图一律不动，并顺带清掉已失效的登记项。
- `_sendable_image_path()` 增加可选 `on_created` 回调：`_img()` / `_sendable_path()` 统一传入 `_remember_sendable_temp()`，副本一生成就登记；未传回调时保持旧行为，不影响复用方。
- 直发链路 `_send_image_with_recall()` 与图库取图直发处加 `finally` 清理，发送成功或失败都立即删副本；不等待自动撤回任务结束（撤回只操作平台消息 id，不读本地文件）。
- 走框架结果链的图用 `_hook_register("after_message_sent")` 注册钩子：AstrBot 在 respond.stage 真正交付消息后、清空 result 前回调，此时按 `event.get_result().chain` 清理；老版本没有该钩子时退化为普通方法，仍由 `keep_temp_hours` 兜底。
- `_cleanup_temp()` 顺带丢弃文件已不存在的登记项，避免集合长期残留陈旧路径。
- `tests/test_avif_sendable.py`：新增登记回调与「只删链内副本、原图不动、未发送的副本保留」断言；`py_compile` 与相关发图自检通过。`test_merge_ai_reply.py` 的 `test_merge()` 在 HEAD 上即因测试桩缺 `_img` 而失败，与本版无关。

## v8.16.0（LoRA 可批量停用/启用；停用的工作流关联 LoRA 不再加载）

**需求**：LoRA 库条目需要「全局停用」总闸——一次性停用多个 LoRA 后，所有工作流（含工作流 JSON 里写死的内置 `LoraLoader`）都不再加载它们，不必逐个工作流改 `loras_text`。

**根因**：此前只有两个互不相干的开关：① 工作流 `loras_text` 第 3 位的启用位（`/loraon` / `/loraoff` 改的就是它），只影响单个工作流；② 工作台本次调用的 `disabled_loras`（前端临时取消勾选），作用域只有那一次出图。全局库条目压根没有 `enabled` 字段，老数据里偶尔出现的 `enabled` 也被 `_lora_lookup` / `comfyui_loras` 完全忽略（v7.9.5 甚至专门去掉了按它过滤，因为历史数据缺字段时曾把整库滤空）。于是不管怎么「关」，只要用户原话说出名字、LLM 传了 `loras` 参数，或工作流自带节点写死了文件名，文件照样加载。

**修复**：
- `_conf_schema.json` 的 `loras` 条目新增 `enabled`（bool，默认 true；旧配置缺字段按启用，兼容 `0`/`false`/`关` 等写法）。`_lora_library()` 把归一后的 `enabled` 透给所有下游，`comfyui_loras` 与 `/loralist`、`/绘图工作流lora` 不再推荐停用项。
- `LorasView.vue`：「批量管理」进入多选，支持「全选当前筛选 / 批量启用 / 批量停用」，单卡也有「停用/启用」按钮、编辑弹窗有开关；停用二次确认，乐观更新 + 整表写回 `POST config`，失败回滚。工作台 `LoraPicker.vue` 与 `/studio/bootstrap` 的可用名单同步滤掉停用项。
- `main.py`：出图最开头用 `_disabled_lora_names()` 汇总停用条目的「名称 / 文件名 / 别名」，并入 `disabled_loras`，后面启用合并、角色触发词、工作台取消勾选共用同一份名单；`_loras_of()` 把工作流开关与全局开关取交集；`active_map` 再按 `_lora_lookup()` 复核一遍，防止别名/简写/版本后缀把停用项换名捞回来。查库、原话命中、预设/触发词链路一并排除。
- `workflow_builder.apply_loras()` 仍负责普通配置项的「真禁用」（删节点重接 model/clip）；新增 `_disabled_builtin_lora_nodes()` 处理 protected 的工作流内置 LoRA——按节点里的 `lora_name`（含 `.safetensors` 文件名）匹配停用条目，调 `_bypass_and_delete()` 真删并重接上下游，不加载文件、不占显存。
- 新增 `tests/test_lora_global_enabled.py`：纯函数覆盖旧配置兼容、停用名单、内置节点匹配，并静态守卫出图接线顺序、schema、前端批量 UI 与工作台过滤。

## v8.15.1（基础工作流封面看不了大图；C 站抓取把名字改成了模型标题）

**现象**：基础工作流卡片上的封面只能点开「上传封面」编辑器，没有看大图的入口；编辑弹窗里填了 C 站链接点「抓取」，工作流名称被替换成 C 站模型标题，保存后出图指令 / 工作流引用跟着失效。

**根因**：
1. `BaseWorkflowsView.vue` 的封面容器 `@click` 直接绑 `openCover(w)`，只弹 `CoverEditor`（替换封面）；整页没有挂载 `ItemViewer` / `ImageViewer`。对照「工作流」「LoRA」页都有点封面看大图的能力，基础工作流页漏了。
2. `fetchInfo()` 第 466 行 `if (d.title) editForm.value.name = d.title;`——后端 `baseworkflows/fetch` 本来**不写库**（只下载封面到 `basemodel_assets/` 并返回 title/description/image），是前端把 C 站标题塞进了名称字段，随后点「保存」经 `baseworkflows/meta` 白名单落到 `base_workflows.name`。

**修复**：
- `BaseWorkflowsView.vue`：有封面的卡片点击改走 `openImage(w)` 看大图；无封面仍走上传编辑器，操作区「上传封面」按钮不变。挂载 `ItemViewer`，左右箭头可在全部基础工作流封面间切换；大图右侧展示名称 / 类型 / 底模 / 模型 / 原始文件 / 封面文件 / 解析状态 / 描述 / C 站链接。
- `ItemViewer.vue`：`applyItem()` 识别 `bm:` 前缀，改走 `basemodels/image` 取 `basemodel_assets/` 里的原图；无前缀仍走 `lora/image`，「工作流」「LoRA」两页行为不变。这与 `v-cover-lazy` 的前缀口径一致，不需要把封面复制进 `lora_assets/`。
- `fetchInfo()`：删掉 `editForm.value.name = d.title`，抓取只补封面 / C 站链接 / 描述；C 站标题改在成功提示里展示供人工参考，名称字段保持原值。后端与存储层零改动。
- `tests/test_baseworkflow_meta.py`：新增守卫——`fetchInfo` 函数体不得出现 `editForm.value.name` 或 `updates.name`，且卡片大图入口 / `bm:` 前缀 / ItemViewer 的 `basemodels/image` 分支必须存在。

## v8.15.0（老 Pillow 打不开 avif，转码会静默回退）

> 按本仓库进位约定，Z 到 10 进位为 Y+1，故 v8.14.9 之后直接到 v8.15.0，不出现 v8.14.10。

**现象**：v8.14.9 的 avif→png 转码依赖 Pillow 解码；Pillow 11.3.0 以前没有内置 AVIF 支持，`Image.open()` 会抛 `UnidentifiedImageError`，被 catch 后回退原图，QQ 那边依旧报 921——看起来像修复没生效。

**根因**：`requirements.txt` 写的是 `Pillow>=10.0.0`，旧环境不会自动升到带 AVIF 解码的版本。

**修复**：
- `requirements.txt`：Pillow 下限提到 `11.3.0`（该版本起内置 AVIF 解码）。
- `main.py`：转码失败日志补明确指引（升级 Pillow 或装 `pillow-avif-plugin`），避免再排查成「转码逻辑没跑」。

**口径**：v8.14.9 的 zip 已保留在 `dist/`，请安装本版；两版代码差异仅上述依赖下限与告警文案。

## v8.14.9（出图是 avif 发不到 QQ；大图信息补上文件后缀）

**现象**：出图改为 avif 后，图能在 WebUI 图库里看到、但发不到 QQ 群。AstrBot 报 `respond.stage:400 Failed to send the message chain`，底层是 `ActionFailed retcode=100 wording='highway upload error_code=921 (cmdId=1004 ... fileMd5=...)'`。同样的图在私聊、图库预览里都正常，只有走 OneBot highway 上传时失败。

**根因**：QQ 的图片上传通道不接受 AVIF。QQ 官方机器人富媒体接口明确只列 `jpg/png/gif/webp/bmp`；NapCat 走 QQNT 的 highway 上传 avif 时服务端直接拒收（921）。插件此前完全没有格式转换：`convert_webp_to_png` 只管 webp，默认还关闭；而且平台链路把下载到的字节硬编码存成 `.png`——若平台真返回 avif，就是「内容是 avif、后缀是 png」，按后缀判断转码也会漏。所以 avif 一路原样送到 QQ，必失败。

**修复**：
- `main.py` 新增模块级 `_sniff_image_ext()`：下载后按魔数识别真实格式（`ftyp` 后 8:12 为 `avif/avis/mif1/...` 即 avif），ComfyUI 三处下载点与平台一处都改用它定后缀，杜绝「avif 字节 + .png 文件名」的错位。
- `main.py` 新增 `_sendable_image_path()` 与 `self._img()` / `self._sendable_path()`：发送前 avif **恒定**转 png 临时副本（保留 alpha），webp 仍按 `convert_webp_to_png` 开关。转换失败回退原图，不中断出图；图库归档与图生图兜底缓存仍用原 avif 路径，内容寻址不变。
- 所有可能携带成品图的发送点统一改走 `self._img()`：出图主链路、平台出图、放大、抠图、图库取图（历史 avif 图同样被兜住）、合并暂存补发；外部插件调用拿到的 `_send_img_path` 也是转换后的可发送路径。
- `webui-src/src/components/ImageViewer.vue`：大图信息面板在「类型」下方新增「后缀」一行（显示 `.avif` / `.png` 等），并让「下载原图」按 MIME 正确命名 avif 文件；`ViewerImage` 接口补 `ext`。后端零改动——`image_store._row_to_dict()` 本来就输出 `ext`，`gallery/image?meta=1` 已透传。
- `image_store.py`：缩略图 MIME 映射补 `avif` / `bmp`（此前 avif 会伪装成 `image/png`）；`_conf_schema.json` 的 webp 开关 hint 说明 avif 不受该开关影响、一律自动转换。
- 新增 `tests/test_avif_sendable.py`（ast 摘函数，本地无需 astrbot）：魔数识别、avif 转 png、归档原图不被改写、webp 开关语义、png 原样发送，全过；`py_compile` 与 `self_methods_defined` / `module_lists` / 既有自检无回归。

**口径**：这是发送侧兼容，不改变用户的出图格式设置——图库里仍是 avif 原图（新「后缀」字段可直接看到），只在发给 QQ 的那一刻生成 png 临时副本（落在 `temp/`，受 `keep_temp_hours` 清理）。

## v8.14.8（远程检测没开，本地兜底也不生效；图全进「待人工复核」）

**现象**：`gallery.nsfw.remote_mode=auto` 但 nsfw-check/TaskHub 没部署（history 里没有 `nsfw` 注入）时，出图照常发（发送闸确实回退了本地），但图库 / 分享站里看不到这些图——归档全被标成 `review_status=0` 待人工复核，聊天侧召回的编号空间也把它们排除了。看起来就是「远程没开，本地检测也没跑」。

**根因**：v8.13.0 落地的降级口径（`docs/TODO-审核与NSFW展示策略.md` §5.3 / §10-4）是「远程不可用 → 卡待人工，不按本地分放行」，`image_store.py` 的 `archive_image` 有一个 `elif remote_expected:` 分支，只要 `auto` 且远程结论不可用就直接写 `review_status=0, review_auto=0`。本地检测其实照常跑了（`_detect_nsfw(remote=None)` 回退本地），只是分数只写 `nsfw` 位作参考，不参与复核裁决。旧 CHANGELOG v7.12.1 又写着 auto「没注入则自动回退本地」，两处口径打架，排查时很容易误判成检测没跑。

**修复**：
- `image_store.py`：删掉 `elif remote_expected:` 待人工分支，auto 远程不可用 / 未注入时与纯 local 同口径——按本地分自动裁决 `review_status=2/1`、`review_auto=1`、`review_level=explicit/safe`；`remote_expected` 参数保留兼容调用方，仅打一条 debug 日志说明走了回退。远程**确实给出** `review` 结论时仍标待人工，主判地位不变。
- `main.py`：`_nsfw_remote_expected` / `_nsfw_pre_from_remote` 的 docstring 同步新口径（服务停机与 `level=unavailable` 都回退本地，不再说归档卡人工）。
- `_conf_schema.json`：`remote_mode` 的 hint 改写为「远程不可用回退本地，仅远程给出 review 才进复核」，去掉旧的「卡待人工复核、不按本地分放行」。
- `docs/TODO-审核与NSFW展示策略.md`：§2.4 真值优先级、§5.3 降级、§10 决策 3/4、顶部「当前进展」同步；保留远程可用时本地仅参考 / 分歧预警的定位。
- `tests/test_nsfw_remote_mode.py`：新增守卫——schema 文案、源码不得复活 `elif remote_expected:` 分支、真实 `ImageStore.archive_image` 三种场景（本地 NSFW→2 / 本地安全→1 / 远程 review→仍 0），共 27 项全过；`test_nsfw_cmd_reply.py` 与 `py_compile` 无回归。

**口径变更**：这是设计决策回退（v8.13.0~v8.14.7 卡人工 → v8.14.8 回退本地）；本地 OpenNSFW 在远程不可用时重新成为裁决依据，误判风险由远程主判与人工复核页兜底（远程有结论时仍以远程为主）。

## v8.14.7（基础工作流只能整库导出，想拿单张工作流的 JSON 没有入口）

**现象**：基础工作流页只有顶部「导出 JSON」，一次把整个库打成一个备份包；想单独下载某张工作流的 JSON 文件，页面上没有入口。

**根因**：后端其实早已有 `GET /baseworkflows/json?id=<id>`（`webui_api.py` 的 `baseworkflows_json`，内嵌 Page 与独立 WebUI 的映射都已注册），返回库里存的 JSON 文本；只是前端 `BaseWorkflowsView.vue` 从未调用它，卡片操作区也没有对应按钮。

**修复**：
- `webui-src/src/views/BaseWorkflowsView.vue`：卡片操作区新增「导出JSON」按钮，调用 `baseworkflows/json` 取 `content`，用页面已有的 blob + `<a download>` 落盘；文件名取工作流名称（清掉非法字符、去掉 `.json` 后再补回），空名称回退 `baseworkflow_<id>.json`。
- 从 `downloadJson()` 抽出 `downloadText()`：单条导出直接下载原文本、不重新序列化，保留入库时的排版；整库导出仍走原路径、文件名不变。
- 导出期间按钮显示 loading，失败只提示错误、不误报成功；后端与两条 WebUI 通道零改动。

**口径**：导出的是入库的 API 格式 JSON（磁盘 `workflow_uploads/<名>_<sha16>.json` 与 `wf_json` 同源）；画布保存的 UI 格式上传件在入库时已转成 API 格式，不再保留原始 UI 字节。

## v8.14.6（固定了工作流，LoRA 却查全库；没用 LoRA 还谎报「用鲸鱼娘画好啦」）

**现象**：会话里固定了工作流后让 bot 画图，bot 没有找这个工作流底模的 LoRA，而是把别的底模的 LoRA 也当成「找到了」；最终图里根本没挂 LoRA，回复却说「有鲸鱼娘的 LoRA，我来画一张。画好啦…」。

**根因**（三处叠加）：
1. `comfyui_loras` 工具完全不读当前会话的工作流——`base_model` 参数纯靠 LLM 自觉传，固定工作流对它毫无约束，默认列全库；而且查不到时还有一档「该底模下没有就列出全部供参考」的兜底，直接把其他底模的同名 LoRA 端上来。
2. 出图时 LoRA 底模硬校验读的是 `wf["base_model"]` 原始字段——新版工作流只有 `base_id`，这个字段恒空 → 校验走「按原样注入」放行，跨底模 LoRA 被塞进图里或静默丢弃。
3. 被拒绝的 LoRA 只写 `logger.warning`，工具成功返回只说「图已生成」，LLM 看不到任何「没用上」的信号，于是凭「我填过 loras 参数」邀功（v5.12.4 就记过同类事故）。

**修复**：
- `main.py` `llm_loras`：用 `_resolve_workflow(..., apply_session_pin=True)` 取当前会话实际生效工作流的底模（含固定工作流），自动按它过滤，无需 LLM 传参；底模比较统一走 `_bm_key` 归一化（与出图硬校验同口径）。近似匹配只放宽「版本后缀」，底模/分类约束不放宽；删除「无命中列全库」兜底，查不到时明确告知「当前底模下没有，不要填其他底模的同名 LoRA」。
- `main.py` `_do_draw`：底模硬校验改用 `_wf_base_model(wf)`（新版 base_id → 基础工作流 → 底模库，旧版回退本字段），覆盖新版工作流；被拒 LoRA 连同原因写进 `stats["lora_rejected"]`，实际生效的写进 `stats["lora_enabled"]`。
- `main.py`：新增纯函数 `_lora_reality_hint()`，把「实际生效 / 请求但未生效」的事实回传进两条出图工具的成功文案，并明确禁止 LLM 把不在生效列表里的 LoRA 说成用了。
- `skills/comfyui-draw/SKILL.md`：调用前播报只允许「我去查一下」这类过程，禁止预告「有 XX LoRA」这类结论；鲸鱼娘示例同步收敛。
- 守卫 `tests/test_lora_base_filter.py` 新增 3 项（工具不跨底模放宽 / 出图用生效底模校验且拒绝回传 / reality 提示的启用-拒绝-去重），连同既有 4 项共 7 项全过；`workflow_v7` 25 组、`module_lists`、`self_methods_defined`、`session_group_fix` 全绿。

## v8.14.5（会话页新加的群/好友要手动点「同步联系人」才出现）

**现象**：机器人新加了群或好友后，会话管理页里始终没有对应条目，必须手动点一次「同步联系人」才刷出来。

**根因**：会话底表 `sessions.db` 只有两条写入路径——出图时登记、手动同步联系人。新群/新好友在第一次出图、且用户没点按钮之前，永远不会被写进表里，列表自然看不到。

**修复**：
- `main.py`：新增 ALL 消息钩子 `_session_remember_on_message`，任何用户消息都把当前会话 upsert 进底表（复用 `_session_remember_draw` 的 UMO 归一与命名口径，避免制造「人名假私聊 / 同群两条」历史脏行；同会话 30 秒节流，机器人自己/系统消息不登记）。新群/新好友一发言即出现。
- `webui_api.py`：`session_sync_contacts` 增加 5 分钟节流——会话页进入时的自动同步不会反复打 OneBot；上次同步报错时不节流，便于 OneBot 恢复后自动重试；手动点按钮传 `force=1` 仍强制拉取。
- `SessionView.vue`：进入会话页先显示已有列表，随后静默同步联系人；确有新数据才刷新，失败静默不弹错误（按钮仍可手动重试）。
- 守卫：`test_session_group_fix` / `test_session_store` / `test_session_umo` / `test_session_isolation` / `test_module_lists` 全过，`compileall` 通过。

## v8.14.4（说「不要用角色卡」仍走角色卡图生图：退出词漏了中间那个「用」）

**现象**：用户说「你画张鸣潮达妮娅，就用moss和这个极简风，不要用角色卡」，bot 仍用角色卡的图生图 + 主参考图出图；提示词末尾还被程序化拼回一句「严格按用户要求执行：…不要用角色卡。」，画风也被写成「现代日式动画」，用户点名的「极简风」被冲掉。

**根因**：
1. `main.py` 的 `_ROLE_EXIT_RE` 只收「不用角色卡 / 不要角色卡 / 别用角色卡」，「**不要**用角色卡」中间多一个「用」就漏判 → `_wr_exit=False`，角色卡分支照常命中用户原话里的角色名，强制图生图 + 主参考图覆盖画面。
2. `role_card.py` 没有流程话术剥除：角色卡详细创作的程序化兜底（`_raw_hint` 拼回）把「不要用角色卡」这类流程指令当画面描述拼进最终 prompt。
3. `main.py` 的「用户有没有自己点画风」判定只认词表里的「风格 / 画风」等词，「极简风」的单字「风」不构成「风格」→ 角色卡页配的 `default_style`（现代日式动画）被当成用户没点画风拼进 hint，LLM 照着写出「把整体画风改为现代日式动画」。

**修复**：
- `main.py`：`_ROLE_EXIT_RE` 统一成 `(?:不需要|不要|不用|无需|不需|别|不)(?:想要|启用|使用|要|用|走)?角色(?:卡|图生图)?`，覆盖「不要用角色卡 / 不需要角色卡 / 别走角色卡」等变体；命中即清会话角色记忆并整段跳过角色卡。
- `role_card.py`：新增 `strip_role_control()` 剥掉流程话术；`main.py` 在确定性编辑指令的创作源 `_plain` 与详细创作 hint `_hint` 两处都先剥一遍，杜绝「严格按用户要求执行：…不要用角色卡。」进 prompt。
- `main.py`：新增模块级 `_user_mentioned_style()`，把画风判定收敛到一处并纳入「极简 / 简约 / 留白 / 纯色 / 扁平 / moss」等词表外写法；用户自己点了画风/模型时，`default_style` 不再拼进 hint，也不再喂给 `build_edit_instruction()`。
- `comfyui_draw` docstring 补硬约束：用户明确说「不要用角色卡 / 不用角色卡 / 别走角色卡」时不调 `comfyui_role`，也不把这类话术写进 prompt。
- 自检 `tests/test_role_card.py` 新增用户原句退出词、流程话术剥除、词表外画风判定等守卫；`test_static_lint` / `test_config_groups` / `test_third_party_flags` / `test_llm_tool_docstrings` / `test_module_lists` / `test_self_methods_defined` / `test_uncovered_modules` 全过。

## v8.14.3（在线生图工作台改步数/CFG 提交后没生效：参数只喂给了 NAI 分支）

**现象**：WebUI「在线生图工作台」高级参数里改 steps / cfg / 采样器 / 调度器，提交后出图仍按工作流页的 ov_* 或基础工作流原值跑。`denoise` 正常，只有「步数等参数」不生效。

**根因**：`_do_draw` 的 `cfg/steps/sampler/noise_schedule` 四个形参只在 NAI 分支传给 `_do_draw_nai_style`，ComfyUI 链路从头到尾没读它们。实际注入 steps/cfg 的只有 `wf["default_steps"]/default_cfg`（来自工作流页 ov_*），sampler/scheduler 只读 `ov_sampler/ov_scheduler`——工作台传的值被完全绕过。

**修复**：
- `main.py`：新增纯函数 `_apply_explicit_sampler_overrides()`，把显式 steps/cfg（含工作台传来的字符串数字）转成 `default_steps/default_cfg` 并清 `steps_off/cfg_off`，sampler/noise_schedule 写入 `ov_sampler/ov_scheduler`；在 `_load_from_base` 之后、`_apply_base_overrides` 之前调用（顺序有守卫测试）。空值 / 0 / 非法值一律跳过，不覆盖工作流配置。
- 同一逻辑对 LLM 工具 `comfyui_draw` 显式传的 steps/cfg 也一并生效（此前同样是死参数）。
- `tests/test_explicit_sampler_params.py` 6 组全过；`test_workflow_v7.py` 25 组全过。

**注意**：只修新版工作流（base_id）路径；旧版工作流仍按老语义只认自身的 `default_steps/default_cfg`，工作台覆盖不适用。

## v8.14.2（MOSS 鲸鱼娘工作流出图报 batch_size 缺失：EmptyFlux2LatentImage 没进 UI 转换表）

**现象**：上传「MOSS-鲸鱼娘-工作流.json」（画布直接保存的 UI 格式）后入库解析通过，出图失败：
`prompt_outputs_failed_validation` / 节点 7 `required_input_missing: batch_size`。

**根因**：v8.14.1 的 UI→API 转换对没有 `widgets_values_named` 的老文件按 `_UI_WIDGET_FIELDS` 位置表还原 widget。该工作流节点 7 是 `EmptyFlux2LatentImage`（`widgets_values=[1024,1536,1]`），表里只登记了 `EmptyLatentImage` / `EmptySD3LatentImage` 两个具体类名，未收录它 → 整个节点 `inputs` 转成空。解析器按默认字段名 `width`/`height` 记为可写，`errors` 却是空的——静默带病入库，直到 ComfyUI 校验才炸。

**修复**：
- `workflow_parser.py`：新增 `_ui_widget_fields()` 按类名模式兜底——含 latent 且含 empty/image，或含 emptynoise 的节点统一按 `(width, height, batch_size)` 还原，覆盖各版本空 latent 节点命名差异。
- 解析期守卫：空 latent 类节点若 `inputs` 里根本没有 width/height，直接报错拒绝入库并提示改用「导出（API）」，不再骗到出图阶段。
- `tests/test_ui_format.py` 新增 MOSS 风格用例（无 named、link 源 ID 是字符串、EmptyFlux2LatentImage）与守卫断言，7 组全过；`test_workflow_v7.py` 25 组全过。

**注意**：已按 v8.14.1 上传的残缺记录不会自动修复（库里存的是缺字段的 API 文本），请到基础工作流页**重新上传原始 UI 文件**（同名同文件会覆盖更新），或手动导出 API 格式再传。

## v8.14.1（基础工作流库直接吃画布保存的 UI 格式：上传即自动转 API 入库）

**需求**：从 ComfyUI 画布「保存工作流」得到的 JSON（顶层 `nodes`/`links`）无法直接上传到基础工作流库，必须先在 ComfyUI 里再走一遍「导出（API）」。用户给出一份 Z-Image Turbo 画布工作流（含 `widgets_values_named`），实测转成 API 后所有角色定位正常，卡点只在文件格式。

**根因**：`workflow_parser.parse_workflow` 按 v7.0.0 设计只收 API 格式（`{id:{class_type,inputs}}`）；旧版 UI 格式守卫只看 `next(iter(prompt.values()))`，而画布文件顶层第一个键常是 `id`/`version`（字符串），守卫命中不了，用户收到的是误导性的「0 个采样器」。更关键的是出图运行时 `_load_from_base` 直接 `json.loads(wf_json)` 做节点手术——就算解析器吃下 UI 格式、原文入库，运行时仍会全盘失效。

**修复**：
- `workflow_parser.py`：新增 `ui_to_api()` / `is_ui_format()`，上传时自动把 UI 格式转成 API 格式。连线从 `links` 还原成 `[源节点ID, 槽位]`；widget 值优先用节点自带的 `widgets_values_named` 无损转换，老版本无该字段时按 `_UI_WIDGET_FIELDS` 位置表兜底（只列解析器关心的节点，未收录的不猜）。格式守卫改成按结构判定，非法 JSON 给出明确错误。
- `workflow_store.py`：`import_json_ex()` 解析通过后把 UI 输入**规范化为 API 文本再落盘/入库**（`converted_ui` 标记随 `info` 回传），保证运行时拿到可手术的 API 图；原始文件名仍保留在 `file_name`，`match_by_filename` 不受影响。
- `webui_api.py` / `BaseWorkflowsView.vue`：上传返回 `converted_ui`，前端提示「UI 格式已自动转 API」，上传页文案更新为 API / UI 均可。
- 自检 `tests/test_ui_format.py` 6 组全过（格式识别 / named 无损转换 / 位置表兜底 / 直接解析 / 非法格式报错 / 入库规范化），`test_workflow_v7.py` 25 组全过；用户原始 Z-Image 工作流直接解析 `errors=[]`。

## v8.14.0（画自己却出成「心」的角色卡图生图：单字名撞上 LLM 提示词里的普通词）

**现象**：一直跟 bot 聊得好好的、它在发自己的图，某一轮突然发成角色卡的图生图；而且每次都是同一个角色（`xin_wuwa` /「心」），动作和之前一模一样。用户明确说了画自己也没用。（log333.log 实证）

**根因**（与 v8.13.9 是两个独立 bug）：`main.py` 角色卡匹配吃的是 `match_role(f"{_u_msg} {positive}")`——把 **LLM 生成的画面提示词** 也当用户输入去匹配角色名。该轮用户原话只是「那重新来张」（不含角色名），但 LLM 写的画面里有「穿白色吊带**背心**」「氛围安静温**馨**」，`role_card.match_role` 用的是裸子串 `nm in t`，角色库里恰好有单字角色「心」（`xin_wuwa`），于是命中。更糟的是：
- 中文里「背心 / 心情 / 爱心 / 温馨」高频含「心」，所以每轮必中同一个角色；
- 命中后强制切「qw21t图生图」+ 注入「心」的主参考图，LLM 原本写好的「霜岛绫本人」画面被确定性编辑指令覆盖，指令内容又只有「那重新来张」这种空话 → LLM 现编一段「现代简约室内」，动作贴着参考图复制 → 就是用户看到的「提示词牛鬼蛇神、动作一模一样」。

**修复**：
- `main.py`：原生聊天角色匹配**只吃用户原话** `_u_msg`，绝不拼 LLM 的 `positive`；只有 Studio「用这个角色生图」显式 `use_role_card=True` 且原话为空时，才继续匹配 `positive`（那种场景角色名是用户从角色页选好写进 prompt 的）。
- `role_card.py`：单字角色名禁止裸子串匹配，要求出现在「画/发/来/要/张/个」等触发词后、且后接量词/标点/句尾——「画心」「画张心」「心酱」算命中，「背心」「爱心」「好心情」不算。多字名匹配规则不变。
- 退出词补「画她自己 / 发张他自己」等第三人称变体。
- 自检 `tests/test_role_card.py` 新增误命中复现守卫（背心/温馨/爱心/好心情不命中、画心仍命中、match_role 不拼 positive），连同 v8.13.9 的断言全过。

**关于那一大坨负面词**：不是插件注入的，是 LLM 调 `comfyui_draw` 时自己写进 `negative_prompt` 参数的（日志 line 21 的工具调用里就有，一整串元素周期表/杂物），插件只是照单透传给工作流。若要根治需约束 LLM 的工具参数，非本次改动范围。

## v8.13.9（「发张你自己」仍发上次画的角色：自身入画没被识别为退出角色卡）

**现象**：画过角色库里的某个角色后，接着说「发张你自己」，bot 仍发那个角色，回不到人格/知识库里的自身形象。群聊里更偶发——A 画过的角色会被 B 的「再发一张」复活。

**根因**：
1. `_ROLE_EXIT_RE` 只认「我 / 自己」，不认「你」：`画你自己 / 发张你自己 / 再发张你自己` 全部漏退出，会话记忆 `g_session_role` 没被清、角色卡分支也没被跳过。
2. 角色匹配是 `match_role(f"{_u_msg} {positive}")`，而出图工具文档引导 LLM「翻会话内之前画该角色用过的提示词」找自身锚点——LLM 把上次那个角色的名字/tag 写进 positive 后，再次命中同一张角色卡，随后 `positive = _instr` 的确定性编辑指令覆盖掉自身锚点，死锁在那个角色上。
3. `g_session_role` 键只用群 UMO（`_session_umo_of`），同群所有用户共享一条记忆，30 分钟内跨用户串角色。

**修复**：
- `_ROLE_EXIT_RE` 补齐 `你 / 你自己 / 你的自拍 / 画你 / 来张你自己 / 自拍` 等自身入画说法；用 `(?!们|和|跟|与|、)` 豁免「你和 XX 的合照」这类多角色请求，不误伤正常角色卡出图。
- 新增 `_role_session_key()`：角色记忆主键改为「会话 UMO + 发送者」，群聊按人隔离；私聊 UMO 已含用户，取不到 `get_sender_id()` 的外部合成 event 回退原 UMO。
- 绘图工具 docstring 加硬约束：②「翻会话内之前画该角色用过的提示词」只认 bot 人格自己的锚点，用户点名的别的角色 / 角色库角色的提示词绝不能当「你自己」的形象。
- 自检 `tests/test_role_card.py` 新增退出词命中/不误退、续画词优先级、群聊按人隔离、无 sender_id 回退、docstring 守卫等断言，全过；`compileall` 通过。

## v8.13.8（/涩图检测 结果话术再收敛：来源/队列/命中证据）

三个用户反馈：
1. 结果里出现「云端检测·免排队」——队列信息对结论无意义，提交时提示就够了；
2. 记录号没必要展示；
3. 「命中部位：女性面部」太儿戏——露脸说明不了涩涩，nudenet 的部位标签不等于命中证据。

修复：
- 来源只写服务名（远程 `TaskHub` / 本地 `本地检测`），删掉 `·排队第N位` / `·免排队`；结果里不再出现任何队列信息。
- 删掉记录号展示（仍随归档入库，复核写通照常用，只是不吐给用户）。
- 命中部位改为**证据白名单**：只认暴露类标签（胸部暴露/露点/私处暴露/臀部暴露等），`FEMALE_FACE`/`EYE`/`*_COVERED`/`FEET_*` 等一律忽略；且只有判为涩涩/擦边时才报，安全档不再展示部位行。
- 自检断言同步收紧（来源 TaskHub、无排队位置、无记录号、脸/眼不在证据白名单），`test_nsfw_cmd_reply.py` 全过。

## v8.13.7（/涩图检测 用户文案去掉内部技术名词）

v8.13.5 的判定回复把内部链路名直接吐给用户（「TaskHub 队列」「nsfw-check 直连」「open_nsfw」「gallery.nsfw.check_url」等），这些是部署/配置项，不该出现在聊天里。改为大白话：来源只有「云端检测」/「本地检测（仅整体概率，无部位定位）」，阈值查询文案只说「已启用云端检测」/「当前为本地检测」，排队位置保留为「·排队第N位」。内部名词只留在代码注释与日志（排错用）。新增 AST 守卫 `test_no_internal_terms_in_user_text` 扫描 `cmd_nsfw` 的字符串字面量（豁免 docstring 与 `_cfg` 配置 key），防止以后再漏。纯文案调整，检测逻辑不变。

## v8.13.6（/涩图检测 检测中提示精简）

v8.13.5 把「检测中」提示塞进了队列机制说明（TaskHub 排队/显存够直接执行等），对用户是噪音——他们只关心指令已在跑。改回一句「⏳ 检测中，请稍候…」；队列、来源、部位等细节留在最终判定里给。纯文案调整，检测逻辑不变。

## v8.13.5（/涩图检测 走 TaskHub 队列 + 判定回复完整化）

**现象**：`/涩图检测` 命中涩涩内容时只回一句「可能性约 xx%」，没说哪里命中、结论出自哪条链路；远程判定偶尔回退本地，看不到部位标签。

**根因**：指令远程检测 `_nsfw_detect_remote` 的 HTTP 超时写死 30s，而 TaskHub 中转是「统一队列 + 内部阻塞等待槽位」（显存够直接执行、不够排队，最坏 queue_wait+infer_timeout≈240s）——排队时插件先断连回退本地 open_nsfw（只有整体概率、无部位定位）。即使远程成功，回复也只拼了 level + 部位，没暴露来源、排队、分歧、记录号。

**修复**：
- `_nsfw_detect_remote`：超时改为读 `gallery.nsfw.cmd_detect_timeout`（默认 240s，钳制 30~900），`sock_read` 同步；顺带读 TaskHub 的 `X-Queue-Position` 响应头，回填 `_via`（direct/relay）/`_queue_pos`/`_elapsed` 内部键（下划线前缀，不污染 nsfw-check 契约）。
- `cmd_nsfw`：`_detect_one` 把 action/来源/排队位置/耗时/记录号一并带回；`_desc` 重写为「结论 + 可能性 + 来源 + 命中部位 + 分歧」完整话术，单图另附记录号与耗时、多图精简防刷屏；本地回退如实标注「仅整体概率、无部位定位」并给出接入远程的方法。
- `/涩图检测 阈值` 回复区分「直连 / TaskHub 中转 / 未接入远程」三种状态，说明远程由 nsfw-check 分档、不受本地阈值影响。
- 「检测中」提示说明远程走队列、显存够直接执行否则排队。
- 新增配置 `gallery.nsfw.cmd_detect_timeout`（WebUI 落在「图片图库」分区，无需改 GROUP_META）；WebUI 图库检测接口按约定不变。
- 自检 `tests/test_nsfw_cmd_reply.py`（30 项断言）全过；`test_nsfw_remote_mode.py` 无回归；`py_compile` 通过。

## v8.13.4（复核弹窗修复 + 图库可显示待复核图）

**问题 1——复核弹窗 UI**：「图片复核」页大图预览弹窗（n-modal preset=card）用
`class="rv-modal"` 配 scoped 样式控宽，但 n-modal 会传送到 body 外渲染，scoped
属性够不到卡片本体，宽度规则实际失效，弹窗按内容自适应、布局局促。改为仓库惯用
的内联 `style="width: min(960px, 94vw)"`（同 SessionView/PlatformsView），并删掉
死掉的 scoped 规则。

**问题 2——待复核图在图库不可见**：后端 `gallery/search`（内嵌 + 独立两通道）早
已支持 `only_reviewed=0` 旁路（TODO §6.2 注释写着"前端开关"），但 GalleryView
从未做这个开关——TODO 只落了一半。补上：
- 工具条新增「显示待复核」开关（悬停提示：复核请到「图片复核」页），开启时
  `gallery/search` 传 `only_reviewed=0`；
- 卡片左上角新增琥珀色「待复核」角标（`review_status=0` 时显示）。

**顺带**：复核页网格与弹窗里的部位标签（FEMALE_FACE 等）复用 /涩图检测 同款
中文映射（NSFW_LABEL_ZH），不再直接吐英文原始标签。

## v8.13.3（/涩图检测 回复话术友好化）

**现象**：`/涩图检测` 远程判定回复直接拼接模型原始英文标签，如
「✅ 安全（远程判定，涩涩内容可能性约 2%）；信号：FEMALE_FACE/FEMALE_BREAST_COVERED」
——安全图挂一排术语"信号"既难懂又吓人。

**修复**：
- 新增部位标签通俗中文映射（对齐 nsfw-check nudenet 17 类目与副模型露点类，
  未收录标签原样展示）：`FEMALE_BREAST_COVERED` → 「女性胸部(有遮挡)」等。
- 安全档措辞弱化为「画面：女性面部、女性胸部(有遮挡)」（只是模型看到的部位证据）；
  review/nsfw 档用「命中部位：…」作为判级证据。
- 帮助文案「附部位信号」改为「附部位说明」，档位描述改用 安全/擦边/涩涩。
- 仅 main.py 文案层改动，检测与归档逻辑不变。

## v8.13.2（PC 侧边栏补上「图片复核」入口）

**现象**：v8.13.0 装上后，部分用户在萌绘控制台侧边栏找不到「图片复核」页（移动端
抽屉里有，PC 浏览器里没有），以为新版没装上或功能没做。

**根因**：WebUI 的导航有两份独立列表——PC 侧边栏是 `App.vue` 的 `menuOptions`
硬编码数组，移动端抽屉读 `router/nav.ts` 的 `NAV_ITEMS`。v8.13.0 新增「图片复核」
入口时只加进了 `NAV_ITEMS`，PC 侧的 `menuOptions` 漏同步；而 `nav.ts` 头注释自称
「单一数据源」，与事实不符，掩盖了这处漂移。

**修复**：
- `App.vue` `menuOptions` 在「图库」与「限额」之间补上「🛡️ 图片复核」（`/review`），
  与移动端抽屉、路由表对齐。
- 修正 `nav.ts` 失实的「单一数据源」注释，注明 PC 侧边栏在 `App.vue`，并同步重写
  `App.vue` 侧注释——新增页面必须两处同步。
- `build_webui.ps1` 重构建产物，版本号注入 v8.13.2。

## v8.13.1（会话固定工作流不再越界覆盖其他插件出图）

**现象 / 需求**：在「会话管理」里给某个群固定了工作流后，其他插件（星语 / 萌萌日程 /
今日老婆 / Studio 等）在同一群用合成 event 调 `comfyui_draw` 出图时，也被强制用这个
固定工作流，没有用插件在自己配置里显式指定的 workflow。会话固定应当只管【本插件的
聊天出图】，不该管辖别的插件主动发图。

**根因**：`_do_draw` 调 `_resolve_workflow` 时写死 `apply_session_pin=not bool(_wr_force_wf)`，
对所有出图调用一视同仁套上「会话固定工作流」。外部插件合成 event 经 `_session_umo_of`
归一到同一群 UMO，`pinned_workflow()` 命中后覆盖了调用方传入的 `workflow` 名。外部插件
其实已经通过 `external=True` / `source` 自我标记，但解析链路从未据此把它们排除。

**修复**：
- `_do_draw` 调用点新增外部调用判定 `_ext_call = _is_external_call(source, external)`，
  `apply_session_pin` 改为 `not bool(_wr_force_wf) and not _ext_call`——角色卡强制、
  外部插件两道开关任一命中都绕开会话固定工作流，交还调用方指定 / 插件默认。
- 原生聊天出图（无 `external`、无 `source`）行为完全不变，群固定工作流照旧生效。
- 新增 `tests/test_session_pin_external.py`（3 组：解析器 pin 开关行为 / 外部判定 /
  调用点守卫），`uv --no-project --python 3.12` 实跑全过。

## v8.13.0（NSFW 复核后台 + 展示策略 + 远程判定零配置接入）

**背景**：nsfw-check（Blue-Eye 多模型检测服务）稳定在 v0.3.0；本插件 v7.12.1 只
落了第一阶段远程判定，且因 `_cfg` 点号路径 bug（config 是普通嵌套 dict，
`_cfg("gallery.nsfw.remote_mode")` 永远落 default）**从未真正生效**。本次完成
TODO-审核与NSFW展示策略.md 第二阶段并修复该 bug。

**主要改动**：
- **零配置接入**：远程检测与复核写通默认走 TaskHub 中转（与绘图链路同地址，
  TaskHub 侧新增 `/nsfw/detect/simple`、`/nsfw/review` 中转端点，Token 只在中转站
  注入）；`check_url`/`check_token` 降级为显式直连兼容项，中转 404 自动试直连。
- **归档全路径写 review_status**：远程 action 映射（review→待人工/block→拦截/
  allow→放行）、auto 模式远程不可用卡待人工（不按本地分放行）、纯 local 模式本地
  自动裁决；存量图启动时幂等迁移（NULL→按旧 nsfw 位标已审核，图库不清空）。
- **展示策略**：图库 WebUI、分享站 `/world /gallery /favorites`、聊天侧召回
  （取图/最新/找标签/列表/搜索/收藏列表）全部排除待复核图；`_gidx_rank` 与取图
  同口径，待复核图移出编号空间（重编号紧凑，放行后回归）。
- **分享站 NSFW 策略**：`show_nsfw_global`（never/blur/original）+ 用户级覆盖
  `show_nsfw_per_user`；blur 由后端写独立标记 `nsfw_force_blur` 强制模糊，不影响
  用户自选的 `nsfw_blur`（图库单图模糊/全局开关不受破坏）。
- **人工复核后台**：WebUI 新增「图片复核」页（路由 /review，汇总卡/筛选/缩略图
  网格/批量/1200px 大图预览/触发部位标签），四端点内嵌+独立两通道均注册；
  复核结论 best-effort 写通 nsfw-check `/records/{id}/review`（插件侧为真值）。
- **`/涩图检测` 指令远程化**：safe/中间带/nsfw 分档 + 部位信号 + 分歧提示；
  失败回退本地 OpenNSFW。`/nsfw阈值` 回复注明是否走远程。
- **待复核图发送策略** `review_send_policy`：`send`（默认，先发后审）/
  `block_group`（群聊白名单外不直接发送待复核图，文生图/放大/抠图三闸 +
  取图 sha 直取兜底；私聊照发；NSFW 拦截不受影响）。
- **故障语义统一**：远程给不出结论（停机/level=unavailable）→ 发送闸回落本地
  检测、归档一律待人工，都不能当"安全"放行；unavailable 此前会被当安全图放行，
  已修。
- 其余：`_row_to_dict` 补暴露远程/复核字段；`_nsfw_pre_from_remote` unavailable
  回落本地；图库 review 相关 5 个新列（record_id/labels/review_level/by/at）。

**验证**：py_compile 全过；TaskHub NsfwChecker 真实 8890 冒烟（simple 契约/预热
跳过/available 归一）；中转层 detect/review/404 透传冒烟；ImageStore 复核链路
19 项断言（归档五路径/迁移/过滤/复核读写/重编号）；`/records/{id}/review` 端到端
review_state=passed；双前端构建 + vue-tsc 新文件零错误。

## v8.12.5（聊天追问不拼回绘图 prompt）

**用户实测**：v8.12.4 的换装提示词已经写对（具体新服装、不再重复），
但末尾仍多一句 `严格按用户要求执行：还有的其他衣服吗。`——
「还有的其他衣服吗」是用户接着聊天追问，不是画面描述，塞进绘图 prompt 毫无意义。

**根因**：v8.10.2 的「用户原话强制拼回」兜底不区分原话类型，
把任何用户消息（含问句、附和）都当画面要求拼回。

**修复**：新增 `_HINT_CHATTER_RE`，识别「吗/呢/么/吧」结尾的问句、「？」结尾、
以及「继续/再来/换一个/好的」等纯对话语句；拼回前先剥掉自动追加的画风后缀再判定，
命中则只记日志、不拼回。具体画面要求（「把衣服换成制服，背景改为海边」）照旧拼回。
守卫测试用 AST 抽真正则验证两类输入。

## v8.12.4（换装提示词：写出换成什么衣服 + 去掉重复拼回）

**用户实测提示词**：说「给 xx 换套衣服」，最终提示词只有
「新服装完全替换参考图原有服装，原服装的款式与轮廓不要残留」这句**约束**，
通篇没写「换成什么衣服」；而且整段确定性编辑指令被**重复拼了两遍**
（第一遍 LLM 扩写，第二遍「严格保留以下画面内容：按以下内容调整画面：…」）。

**根因**：
1. `build_edit_instruction()` 的换装句只写「完全替换原服装」，那是告诉模型「别留旧的」，
   不是告诉它「换成什么」。用户没指定款式时模型无从下手，容易保留原衣服。
2. v8.10.3 的 `_llm_hint = positive` 逻辑：v8.11.0 起 `positive` 已被确定性编辑指令
   接管，auto_detail 却把它当「用户完整画面」再创作一遍；末尾又用 `_raw_hint`
   把同一段指令压缩拼回 → 同一内容出现两遍。

**修复**：
- `build_edit_instruction()` 区分「用户点名具体服装」（比基尼/制服/和服…）与
  「只说换套衣服」：后者追加「设计一套与参考图明显不同的新服装，具体写明颜色、
  款式与材质；用它完全替换…」。`_role_card_detail_prompt` 系统提示词同步加
  【换装·必须写出「换成什么」】硬约束。
- 新增 `_wr_instr_applied` 标志：确定性指令接管 `positive` 时，auto_detail 的创作源
  继续用**用户原话**，不再拿指令本身扩写+拼回，消除重复。
- 守卫：`test_role_card` 验证具体/泛化换装两种指令、创作源切换、系统提示词新条款。

## v8.12.3（修 v8.12.2 外部调用崩溃：_wr_entry 未初始化）

**现象**：用户升级 v8.12.2 后，日程主动配图触发 `llm_draw` 工具异常：

```
File "main.py", line 8848, in _do_draw
    if (_wr_entry and str(_wr_entry.get("ref") or "").strip()
UnboundLocalError: cannot access local variable '_wr_entry' where it is not associated with a value
```

**根因**：v8.12.2 让外部调用整段跳过角色卡 `try` 分支，而此前 `_wr_entry` 只在分支内 `match_role()` 时赋值；但后面的 `auto_detail` 判断（8848）**无条件**读它。原生聊天仍会走分支所以没暴露，外部调用（日程 / 星语 / 老婆插件）必炸。

**修复**：在角色卡分支之前初始化 `_wr_cid = None` / `_wr_entry = None`，保证任何路径都有定义。`test_role_card` 新增 AST 守卫：从 `_do_draw` 真身代码确认 `_wr_entry = None` 出现在首次读取之前。测试全过。

## v8.12.2（角色卡回归本位：只对原生聊天生效，老婆插件不再被萌绘反向接管）

**用户指正**：老婆插件本来就有自己的角色卡，萌绘的角色卡数据就是从它那边同步来的；它自己调萌绘时还要走萌绘的角色卡链路，是本末倒置。

**核实证据**（老婆插件仓库）：
- `main_ref_map()` 只是它**对外暴露的只读契约**，老婆自己的出图代码完全不读它（`main.py:82-89,137-148`）。
- 老婆自己走 `strategy.ref / draw_ref / refs`（`draw.py:350-369,445-456`），提示词由 `prompt_gen.py`（`build_artist_prompt` / `build_generation_prompt`，含 `tags_en` 与角色固有特征）生成。
- 它调萌绘时已备好 prompt / workflow / 显式参考图，并固定传 `source="萌萌今日老婆" / external=True / silent=True / raw_prompt=True`（`draw.py:278-287,462-527`）。
- 而萌绘旧逻辑在 prompt 含角色名时会读它的映射、**用合成桩的空 `message_str` 重拼一条通用编辑指令覆盖掉这段准备好的 prompt**，还翻转 i2i、覆盖工作流/尺寸/negative。纯破坏。
- 萌绘 Studio 同样受害：角色页「用这个角色生图」只是把名字追加进 `positive`（`StudioView.vue:289-297`），命中后用户的最终文本被同一条通用指令覆盖。

**修复**：
- 废弃 v8.12.1 的 `_ROLE_CARD_EXTERNAL_SOURCES` 白名单。`_role_card_source_allowed()` 现在只对**原生聊天**（`source` 空、非 external）返回真；所有外部调用（老婆插件 / 日程 / 星语 / 伴侣 / 未来第三方）默认完全不进角色卡链路，**都不需要改自己的代码或配置**。
- 确需角色卡的外部调用方必须显式传 `use_role_card=True`。Studio 的「用这个角色生图」是显式意图，已在 `studio_api.py` 显式 opt-in 保留该功能。
- `raw_prompt=True` 的调用方 prompt 视为最终文本：角色卡只**追加**保身份/重设计服装姿势的约束，不再整条替换；合成桩（`message_str=""`）改以调用方 `positive` 作画面来源。
- v8.12.0 的「画自己可退出 / 换装换姿势不贴参考图 / denoise 可配」全部保留，只对原生聊天生效。
- 守卫：`test_third_party_flags` 验证四类外部来源全部拦下且 Studio 显式 opt-in；`test_role_card` 验证 `raw_prompt` 不覆盖；`test_static_lint` / `test_config_groups` 全过。

## v8.12.1（角色卡改为默认安全：外部插件一律跳过，不再逐个插件加参数）

**用户质疑**：v8.12.0 的 `use_role_card=False` 要每个调用方插件都改一遍——那以后星语、伴侣、任何第三方插件是不是都要跟着改？答案是不该这样。

**根因**：opt-out 放在调用方，默认值就是「所有外部调用都可能被角色卡接管」，属于默认不安全。角色卡的数据源是老婆插件自己，其它插件提示词里出现的人格名/角色名只是描述，不是「我要用老婆角色卡」的声明。

**修复**：萌绘侧改为**来源白名单**（默认安全）：
- 新增 `_role_card_source_allowed()`：原生聊天（source 为空）照旧允许角色卡；外部调用只允许 `萌萌今日老婆`（老婆插件批量补图）与 `webui_studio`（在线生图「用这个角色生图」）两个来源。萌萌日程、萌萌星语、伴侣兼容来源及未来任何第三方插件**默认跳过角色卡**，不需要改它们的代码/配置。
- `use_role_card=True` 可显式越过白名单，`False` 仍可强制关闭（v8.12.0 传入的日程保持兼容）。
- 新增白名单常量与运行时守卫：`test_third_party_flags` 直接 AST 抽真函数验证各来源判定；`test_role_card` 补静态断言。

**结论**：需要走角色卡的调用方只有老婆插件与在线生图（都在萌绘侧登记），其它插件零改动。

## v8.12.0（角色卡三连修：能画回自己 / 换装换姿势不再贴参考图 / 外部调用可跳过角色卡）

**用户反馈**（三个问题同源，都是 v8.7~v8.11 角色卡链路引入）：
1. 跟 bot 聊过某个角色之后就再也画不回自己——记忆/知识库/人格里的自身提示词完全失效；
2. 画角色很死板，强调换衣服还是和参考图一模一样，动作姿势也基本不变；
3. 萌萌日程里明明配了文生图工作流，主动消息却全用角色卡工作流，画出来的人是角色卡里的人，不是日程绑定人格的形象。

**根因**：
- 问题 1：`g_session_role` 会话记忆（键=完整 UMO）在 v8.9.1 被放宽成「本次没提任何角色名 + 有画面描述 → 一律沿用上次角色」，而全仓库**没有清除路径**。「画你自己」因为「自己」不是角色库里的名字，直接被当成续画复活上次角色；即使 LLM 从记忆查到了自身锚点，也会被随后 `positive = _instr` 覆盖。
- 问题 2：`role_card.build_edit_instruction()` 的句尾「**只做上述改动**」要求编辑模型保留参考图未点名的一切（服装/姿势/背景），且这条确定性指令缺少 LLM 详细创作里才有的「新服装完全替换参考图原有服装」。角色卡链路又不覆盖 denoise，低 denoise 工作流原样生效，输出自然贴着参考图。
- 问题 3：日程为锁角色把「角色本人：{人格名}」硬拼进 prompt，anima 用 `match_role(f"{消息} {positive}")` 把它当角色名命中 → `_wf_name = _wr_force_wf or workflow_name` 直接覆盖日程显式传入的工作流，主参考图替换人格形象；会话记忆让后续主动消息持续中招。

**修复**：
- **可退出**：新增 `_ROLE_EXIT_RE`，识别「画自己 / 画我自己 / 取消角色 / 回到原本形象」等显式说法 → `g_session_role.pop(umo)` 并整段跳过本次角色卡；新增 `_ROLE_CONTINUE_RE`，只有「再来一张 / 继续 / 换个姿势」等**续画意图**才允许沿用记忆，恢复「画个新场景」不再被劫持。
- **跨插件 opt-out**：`comfyui_draw` 新增隐藏参数 `use_role_card`（不写进 docstring，LLM 看不到），透传到 `_do_draw`；显式传 `False` 时完全不走角色卡链路。萌萌日程 v1.5.1 起传该参数，保住日程的工作流与人格形象；老婆插件批量补图不传，行为不变。旧版萌绘按未知参数丢弃，安全降级。
- **不再冻结参考图**：确定性编辑指令句尾改为「只保留面部/发型/辨识度；服装、姿势动作、背景与光影按本次描述重新设计，不要照搬参考图的服装与姿势」；涉及换装时自动追加「新服装完全替换参考图原有服装，原服装的款式与轮廓不要残留」；LLM 详细创作的系统提示词同步去掉「只做上述改动」。
- **denoise 可配**：`role_card.denoise` 默认 -1（沿用工作流），>=0 时角色卡链路强制覆盖；角色卡页加输入框（建议换装/换姿势调到 0.7~0.9）。
- **守卫**：`test_role_card` 新增退出词/续画收窄/opt-out/denoise/换装句/姿势句断言；`test_llm_tool_docstrings`、`test_static_lint`、`test_config_groups` 全过。

## v8.11.0（确定性中文编辑指令：画风不再丢、格式不再靠 LLM 发挥）

用户铁证（同一工作流、同参考图、同尺寸，但效果天差地别）：
- Anima 提示词：`1girl, selfie photograph, front camera shot...`（**英文 tag 罗列，完全没有画风**）
- 老婆插件：`将整体画风改为清透水彩绘本（人物面部与发型保持可辨认），裁切为膝上构图...`
  （中文编辑指令，画风/构图/换装/身份锚定齐全）

根因：Anima 的提示词靠 `auto_detail`（LLM 自由发挥）生成——开关一关或 LLM 走神，
用户选的 `default_style` 就完全不进提示词，英文 tag 原样输出；而老婆插件是
**确定性词池拼装**，画风永远在。

修复（学老婆插件的确定性做法）：
- `role_card.py` 新增纯函数 `build_edit_instruction(user_text, style)`：程序化拼
  「用户画面 + 将整体画风改为X（人物面部与发型保持可辨认）+ 默认半身近景 +
  多视图收敛 + 句尾保身份」，照搬老婆插件 `build_local_instruction` 结构。
- `_do_draw` 角色卡链路：命中且有主参考图时**无条件**用它构造 positive
  （不依赖 auto_detail 开关、不依赖 LLM、不受 raw_prompt 影响）——
  保证画风必进、格式必是中文编辑指令。auto_detail 仍可作为后续增强。
- 用户消息去掉角色名/别名后作为画面子句，页面默认画风作为固定画风子句。

验证：`test_role_card`（确定性指令含用户画面/画风/保身份/近景、main 接入）、
`test_static_lint` 全过。

## v8.10.4（原生聊天命中角色卡时，英文 tag 提示词要转中文编辑指令）

用户日志：命中角色卡后最终提示词是英文 tag 罗列
（`front-facing portrait, a girl with long dark straight hair...`），不是
Qwen Image 2.1 图生图要的**中文自然语言编辑指令**；且日志里没有「角色卡·详细创作」
——auto_detail 被 `not raw_prompt` 挡掉了。

根因：工具链路把 `raw_prompt=true` 传进来（`comfyui_draw` 认为调用方已润色好），
而角色卡详细创作条件里写了 `not raw_prompt` → 没做「英文 tag → 中文编辑指令」的
**格式转换**。`raw_prompt` 的语义是「别二次润色」，但角色卡链路需要的是格式转换，
两者不是一回事。

修复：auto_detail 触发条件从 `not raw_prompt` 改为 `(not raw_prompt or not source)`——
**原生聊天（source 空）即使 raw_prompt=true 也做格式转换**；第三方调用（source 非空）
仍尊重 raw_prompt 不碰。这样 LLM 写的英文 tag 会被转成中文编辑指令
（动作+目标+约束 + 句尾保身份），符合 Qwen 图生图规范。

验证：`test_role_card`（原生 raw_prompt 也转换）、`test_static_lint` 全过。

## v8.10.3（根治图文对不上：创作源用 LLM 的 prompt，不用用户短消息）

用户日志实证（深夜阳台+热可可）：
- LLM 传给 comfyui_draw 的 prompt 是**正确的**：`standing on a small balcony at night,
  holding a steaming mug, distant city lights, soft moonlight...`（阳台/热饮/夜景全对）
- auto_detail 覆盖后变成：`把背景改为教室或公寓，绿植、书籍`（全丢了）

**根因**：auto_detail 的创作 hint 用的是 `event.message_str`（用户只说一句"深夜阳台喝杯热的"），
让 LLM 从这句短消息**重新创作**——它理解歪了就编成书房/客厅，把 LLM 已经写在 positive
里的完整画面覆盖掉了。

修复：
- 创作 hint **优先用 LLM 写进 positive 的完整画面描述**（信息已全），只在它比用户消息长时采用；
  长度上限相应放宽到 700 字符。用户消息只作为兜底。
- 程序化兜底的长画面措辞改为「严格保留以下画面内容」（英文描写也合适），
  短用户消息仍用「严格按用户要求执行」。
- 这样 LLM 想好的画面（阳台/热可可）直接进入创作、转成编辑指令，不会再被重新编造成别的场景。

验证：`test_role_card`（创作 hint 用 LLM 画面 / 长画面兜底措辞）、`test_static_lint` 全过。

## v8.10.2（修用户点名的具体元素被 LLM 换成自己编的——图文对不上）

现象（用户实测）：用户说「这次是正面的，厨房里冲热可可」，生成的提示词却是
「把背景替换为明亮的室内教室或整洁的现代公寓一角，书桌、书籍或落地窗」——
**厨房、热可可全没了**，图文完全对不上。

根因：v8.10.1「主动补齐画面，用户没点名的你替他设计」被 LLM 理解成「用户点名的
也可以改」，把自己编的场景替换了用户说的场景。光靠 prompt 约束已经被实证不可靠
（用户反复说不听）。

修复（两道保障）：
1. prompt 加硬约束「用户点名的具体元素=硬事实，必须逐字保留，绝不许替换成你编的」，
   并把「厨房→教室」这个真实事故直接写进 prompt 当反面例子。
2. **程序化兜底（决定性）**：详细创作完成后，把用户原话（去角色名/去默认画风后缀）
   与创作结果比对；只要原话整句不在结果里（LLM 几乎总会改写措辞），就强制把
   「严格按用户要求执行：{用户原话}。」拼到最终 positive 末尾——不依赖 LLM 配合，
   保证用户说的场景/物件一定进提示词。

验证：`test_role_card`（用户点名元素硬事实 / 用户原话强制拼回）、`test_static_lint`
全过。

## v8.10.1（修 v8.10.0 矫枉过正：编辑指令要写全画面，否则和参考图一模一样）

用户实测：v8.10.0 生成的提示词只有「把画风改为现代日式动画…保持只做上述改动」，
出图**和参考图一模一样，什么画面都没有**。

根因：v8.10.0 照搬编辑指令规范时把「只改点名属性、不发明不添加」写成了
「只写用户要求的改动」——用户一句短想法（如「近景特写」）就只产出一句画风/取景，
**没有画面内容**，编辑模型自然几乎原样输出参考图。老婆插件之所以有画面，是因为
它的词池把取景/姿势/背景/光照/画风等多维度都拼成子句，不是只写一句画风。

修复（`_role_card_detail_prompt`）：
- 「只写用户要求的改动」改成 **★★必须把画面写完整**——用户想法往往只有一句，
  要主动补齐画面，按 5 个维度写成动词开头的子句：
  ①取景/景别（默认近景、人物占画面大）②姿势动作与表情（具体在做什么，不要只
  `looking at viewer`）③背景环境（具体地点物件，不要「简单背景」）④光影氛围
  （具体光源质感，不要「柔和光线」）⑤画风（点名/默认时，写具体视觉属性）。
- 字数从 330 放宽到 380（老婆插件同档），明确「五维度每样都要写，宁可每句短一点，
  也不要只写一句画风就交差——那样出图和参考图一模一样」。
- 仍是**编辑指令形态**（动词开头、句尾总括保身份、不写角色名/作品名），
  不是回到成品画面长描写。

验证：`test_role_card`（画面完整性 / 五维度 / 380 字 / 编辑指令形态）、
`test_static_lint` 全过。

## v8.10.0（根本修正：角色卡图生图提示词改为 Qwen 编辑指令，照搬老婆插件）

用户质疑「图生图的提示词好像不是这样写的吧」，并让我参考老婆插件（纯 Qwen Image
2.1 图生图）的成熟实现。调研确认质疑**成立**——我从 v8.6.0 起就走错了方向。

**根因**：角色卡图生图（有主参考图=编辑任务）却让 auto_detail 生成
**400~1000 字「成品画面长描写」**（动作/场景/光影/氛围逐层写）——这是**文生图范式**，
与 Qwen 编辑规范 `skills/qwen-image/qwen-image-edit.md`「只改点名属性、其余按输入图保真、
以操作动词开头写成指令而非成品描述」**结构相反**：长描写等于给模型下了整图重画指令，
于是换装/换画风被冲掉、画风还扯到 90 年代复古。规范文档一直在仓库里，我没按它执行。

**修正（照搬老婆插件成熟做法）**：
- `_role_card_detail_prompt` 完全重写为 **Qwen 编辑指令口径**（对齐老婆插件
  `prompt_gen.py:_SYSTEM_PROMPT` / `build_local_instruction`）：
  - **动作+目标+约束**：以操作动词开头（把…改为／换成／让角色…），句尾一句总括
    「保持面部特征、发型发色与角色辨识度不变，**只做上述改动**」；
  - **保持只锁身份**，不锁服装/画风；不具体重画要保留的东西（越具体越漂）；
  - **换装必写明**「新服装完全替换参考图原有服装，原服装的款式与轮廓不要残留」
    （编辑模型默认保留原衣服——这就是"比基尼没换成"的机理）；
  - **画风**写「把整体画风改为 X（人物面部与发型保持可辨认）」，默认 2026 现代画风；
  - **多视图参考图**写明「只保留一个正面视角，去掉其余拼接」；
  - 字数纪律 ≤330 字，只输出一条指令，不解释不 markdown。
- **画风词表换成老婆插件 ARTSTYLES 的现代词表**（中文写法专供 Qwen 编辑指令）：
  现代日式动画 / 新海诚式电影动画 / 清透厚涂插画 / 轻小说插画 / 潮流插画 /
  赛璐璐上色 / 韩漫半写实 / 电影感厚涂 / 赛博霓虹 / 3D 渲染 …共 16 款，
  复古 90s 放最后（用户点名才用）。schema 与角色卡页 WebUI 下拉同步。
- 对话里临时说的画风仍覆盖页面默认（扩充了新词表的检测关键词）。

验证：`test_role_card`（编辑指令形态 / 330 字纪律 / 完全替换原服装 / 只做上述改动 /
现代画风词表 / 页面同步）、`test_static_lint`、`test_llm_tool_docstrings` 全过，
vite 构建通过。

## v8.9.2（严重修复：换衣服/画风指令被「保持参考图不变」顶掉 + 画风年代乱飞）

用户实测事故：说「换比基尼」，LLM 生成「比基尼款式严格保持与参考图完全一致」——
衣服根本没换；说赛璐璐风，生成「90年代经典手绘动画的洁净感」——用户要的是当代画风。

根因（两处都是我写死的约束过宽）：
1. `_role_card_detail_prompt` 把「服装/配饰」列进「绝对禁止写」+ 三处强调
   「服装保持参考图不变」，把用户明确的换衣指令顶掉了。参考图只该锁「这是谁」，
   不该锁穿什么、什么画风。
2. `STYLE_PRESETS` 赛璐璐档用了 `Classic anime cel-shaded`、油画档用了
   `Classical/古典`，LLM 自由发挥就成了「90年代复古」。

修复：
- 重写 `_role_card_detail_prompt` 核心约束：
  - 参考图只锁**人物身份**（五官/脸型/发色/瞳色/体型），不再锁服装/画风；
  - 新增「★用户点名的改动必须照做」——画风/服装/配饰用户点名时是明确指令，
    必须原样强烈写进提示词；
  - **绝对禁止写「服装/画风保持参考图不变」**，并把「比基尼事故」作为反面例子
    直接写进 prompt 约束（防止再犯）；
  - 画风示例改当代写法（modern anime cel shading / painterly impasto），
    **禁止年代/复古/90年代/classic/retro/vintage**（用户明确要复古才写），
    一律当代/现代质感。
- 同步修正 `comfyui_draw` / `comfyui_role` / `comfyui_style` 的 docstring 与返回提示，
  口径统一（参考图锁身份不锁穿着画风 + 默认当代）。
- `STYLE_PRESETS` 赛璐璐档改 `Modern contemporary anime cel-shaded`、`flat vivid colors`，
  油画档 `classical` 改 `cinematic/Contemporary`，中文去掉「古典/怀旧」措辞。

守卫：`test_role_card` 加「点名服装画风照做」「禁止保持参考图不变」「画风默认当代」
「词表无 Classic/复古」「比基尼事故写进约束」五条。编译 + 静态检查全过。

## v8.9.1（角色卡页配置默认画风 + 续画沿用判定放宽）

用户反馈两点：
1. 画风要能在角色卡页配置，且画风应交给 LLM 自由发挥——不要程序写死词表档位。
2. v8.7.0 的「再来一张沿用上次角色」仍不生效——原因是续画判定用了**前缀正则**
   （`^再来|继续|...`），用户说「帮我再来一张」「换张图」「再来一张之类的」都匹配不上。

修复：
- **默认画风配置**：`role_card.default_style`（10 种画风 + 留空），WebUI「角色卡」
  页工作流面板旁加下拉，与工作流一起保存。实现**极简**——把选中的画风名当作一句
  普通要求（「画成{画风}风格」）追加进 `_role_card_detail_prompt` 的 hint，
  **交给 LLM 自由发挥**生成对应提示词；程序不写死画风词表。
  对话里临时提到画风（水墨/厚涂/赛璐璐/水彩/油画/像素/3D/吉卜力/写实/日系等）时
  **覆盖默认**（只影响那一张）。用户只说角色名、没有画面描述时，有默认画风也会触发创作。
- **续画沿用放宽**：去掉脆弱的前缀正则，改为「本次没匹配到任何角色名 + 会话有记忆
  + 有画面描述」就沿用上次角色。用户明确提了别的角色名时 `match_role` 命中新角色，
  根本走不到回退分支。这覆盖「帮我再来一张」「换张图」「同样的再来」等所有说法。
- 清理：把 v8.9.0 临时加的画风档位 helper 撤掉（`comfyui_style` 词表保留给 LLM 工具用）。

验证：`test_role_card`（默认画风写入 hint / 对话覆盖 / 页面下拉 / 续画放宽 / 去掉正则）、
`test_config_groups`、`test_self_methods_defined`、`test_static_lint`、
`test_llm_tool_docstrings` 全过，vite 构建通过。

⚠️ 会话角色记忆仍是**内存态**，bot 重启后会清空——重启后第一句「再来一张」不带角色名
会退回原行为。如需重启也保留，后续可改持久化。

## v8.9.0（对话改画风：画风成为唯一可改维度 + comfyui_style 通用画风工具）

现象：用户跟 bot 说换画风「从来没变过」；问有没有通用画风。示例图是日系二次元插画
（柔和厚涂 + 赛璐璐、精致大眼睛、浅景深、粉蓝配色）。

根因（不是护栏剥词，是压根没生成）：v8.6.0 `_role_card_detail_prompt` 要求「只写
动作/场景/光影/镜头/氛围五类」——**画风被排除**，用户说「水墨风」要么被忽略、
要么稀释成「柔和氛围」；加上 Qwen 编辑规范「其余按参考图保真」，画风被双重锁死。

修复：
- **`_role_card_detail_prompt`（决定性）**：把「只写五类」扩成「五类 + 画风（用户点名时）」，
  加【画风·用户点名时是唯一允许改的维度】规则——参考图锁的是**人物身份**不是渲染媒介；
  用户说画风必须**明确强烈地写进提示词**，并把风格词翻译成具体视觉属性
  （例：水墨 → ink wash painting / 墨色晕染 / 宣纸质感 / 大面积留白），加一句
  「人物身份、脸、发色、服装保持参考图不变」；明确「只写柔和氛围不会改画风」。
  用户没提画风时不主动写画风词。
- **新 LLM 工具 `comfyui_style`**：内置通用画风词表（水墨/国风、厚涂、赛璐璐、水彩、
  油画、像素、3D 渲染、吉卜力、写实、日系插画 10 种），每种给
  `danbooru 标签 / qwen 中文 / natural 英文` 三档标准写法，支持中英文模糊匹配。
  LLM 拿到用户画风要求时先调它取标准写法，不再写「柔和氛围」这种无效词。
- `comfyui_role` 工具返回提示同步加「画风是唯一允许改的维度」。

配套说明：画风 LoRA 仍受底模限制（Qwen 底模 LoRA 库常无对应项，`comfyui_loras` 的
category 正确值是「风格」不是「画风」）；本次主要靠提示词层实现画风改动。
prompt_guard 护栏经核查**不清画风词**（画师串明确「一律不动」），无需改。

验证：`test_role_card`（画风唯一维度/视觉属性翻译/工具存在/三档词表）、
`test_llm_tool_docstrings`（comfyui_style 1 参数 schema）、`test_self_methods_defined`、
`test_static_lint` 全过。

## v8.8.0（角色卡出图默认近景、人物占画面大）

现象：角色卡出图经常把人物画成远景小人、看不清；用户想要「角色立绘、近一点、
角色在图中占比大」。

根因：全链路只把「景别」当可选枚举列举，没有任何一处要求「占画面大」；而
`auto_detail` 程序化创作（v8.6.0，默认开）的 prompt 只要求「构图镜头写清楚」，
场景/光影写太足反而把人物挤成远景。这条链路上 docstring 不生效（v8.6.0 已验证
LLM 不听 docstring），必须改**决定性的 prompt 构造**。

修复（纯 prompt/negative，不加配置开关）：
- `_role_card_detail_prompt`（决定性）：两种 fmt 前插入「【景别·默认近景】用户没明确
  要全身/远景：写单人近景或半身特写（upper body / close-up / cowboy shot），
  人物占画面主要面积、清晰可辨，不要远景小人；场景光影只作衬托」。
  用 `_want_full`（hint 含 全身/远景/大场景/全景/合影/群像/wide/full body/distant）
  短路——用户明确要全身时不强制近景。
- 角色卡 negative（anti_sheet 段，v8.5.4 挂点）：未命中全身意图时追加
  `full body shot, wide shot, distant view, far away, tiny character, small figure,
  character small in frame, 远景小人`；用户明确要全身/远景时不加。
  只挂角色卡单人链路——不加到全局 default_negative、不加到多人 negative
  （多人贴身必须用 full body/cowboy shot，加了会打架）。
- `comfyui_draw` docstring 四块构图、`skills/comfyui-draw/SKILL.md` 角色卡段同步口径，
  覆盖非 auto_detail 链路。

尺寸词禁令（portrait/landscape/2K）保持不变——近景是构图词，不覆盖工作流尺寸。
竖版 832×1216 兜底 + force_own_size 仍然生效。

验证：`test_role_card`（近景约束 / 全身意图判定 / negative 远景压制 / docstring
口径）、`test_self_methods_defined`、`test_static_lint` 全过。

## v8.7.0（续画「再来一张」沿用上次角色，不再串角色/工作流）

现象：先出一张曳尔沐（命中角色卡、用主参考图 + 角色卡工作流），接着说「再来一张」
却变成别的角色、别的文生图工作流。

根因（两条叠加）：
- 角色卡命中只吃**当次消息文本**（`main.py:8305` `match_role(f"{_u_msg} {positive}")`），
  「再来一张」无角色名；而 hook 又要求 LLM「prompt 里不写角色名」→ 命中必然落空。
- 未命中时 `apply_session_pin=not bool(_wr_force_wf)` 变 True → 会话固定的**文生图**
  工作流强制覆盖，且主参考图不注入 → 完全偏离上一张。

修复（会话级角色记忆，仿 `g_session_workflow`）：
- 新增 `g_session_role: dict[str, dict]`（键 = 完整 UMO `_session_umo_of`，值
  `{"cid","ts"}`）+ `G_SESSION_ROLE_TTL=1800`（30 分钟过期）。真命中角色名且有主参考图
  时写入。
- `_do_draw` 角色卡链路：`match_role` 未命中时，若用户消息是**续画意图**
  （再来 / 再画 / 继续 / 接着 / 还 / 来一张 / 同样 / 照着 / 另(一)张…）且 positive 非空，
  从记忆取上次 cid 回 `_ref_map` 还原 entry，直接走现有角色卡链路——于是主参考图、
  强制角色卡工作流（绕过会话固定 pin）、auto_detail 全部照旧生效。
- 用户明确提了别的角色名 → 正常覆盖记忆、切换角色；跨会话靠 UMO 键天然隔离；
  续画沿用不会重复触发 `auto_detail`（消息去掉角色名后为空）。
- 配置 `role_card.reuse_last_role`（默认开）可关；关闭则每次都按当次消息判断，
  行为回到 v8.6.0。
- 内存态，重启丢失可接受；不改 DB schema / WebUI，最小改动。

验证：`test_role_card`（新增记忆 dict / TTL / 读写 / 续画正则 / 配置守卫）、
`test_self_methods_defined`、`test_config_groups`、`test_static_lint`（pyflakes）、
`test_refine_fallback`、`test_draw_size_decision`（800 组）全过。

## v8.6.0（角色卡短描述自动详细创作：一句话 → 几百~上千字画面）

需求：聊天出图时 bot 生成的提示词太干瘪（`elyms, 1girl, solo, upper body portrait...`），
用户希望像在线生图「🎲 想画面 + 详细」那样自动创作几百上千字的丰富画面。
已验证 LLM 不听 docstring（多次强调仍写角色 tag/空话），所以走**程序化创作**。

新机制（仅角色卡命中 + 短描述触发，其它出图完全不受影响）：
- 新增 `_role_card_detail_prompt()`：调 LLM 把一句想法创作成 6~16 句、300~1000 字
  画面描写（对齐在线生图详细档），带 **no_appearance 硬约束**——绝对禁止写角色名 /
  作品名 / 角色 tag / 发色发型瞳色耳角尾体型服装配饰（外观由主参考图锁定），
  只写动作 / 场景 / 光影 / 氛围 / 构图，且禁 `simple background / soft lighting` 类空话；
  同时禁画质词与比例词。超时至少 150s（详细档输出长）。
- 触发条件（`_do_draw` 内，LLM refine 之后）：命中老婆角色卡且有主参考图 + 用户没自带图
  （自带图=变换意图，不创作）+ 非 raw_prompt / 固定提示词 / MOSS 版面 +
  去掉角色名后描述 ≤ `auto_detail_max_chars`（默认 40）。创作后设 `_detail_done`，
  后续 `_boost_positive` 只补画质前缀、不再二次扩写。
- 配置（`role_card` 块）：`auto_detail`（默认开）、`auto_detail_max_chars`（默认 40）。
- 失败一律保留原提示词，不影响出图。

守卫：`test_role_card` 加 6 条（方法存在 / no_appearance / 跳过二次扩写 /
排除用户自带图 / 配置键）；`test_self_methods_defined`（276 调用）、`test_config_groups`、
`test_static_lint` 全过。

## v8.5.4（角色卡图生图：不跟参考图尺寸，防照搬三视图）

现象：主参考图常是横版三视图，角色卡图生图输出经常跟着变成横图、甚至把三视图
版面照搬过来——用户没说尺寸时应按工作流默认尺寸或竖版。

根因（不在 `_decide_draw_size`）：角色卡链路只注入主参考图 + `is_img2img=True`，
**没传 `custom_size`**；工作流尺寸开关默认 false → 采样 latent 直接来自参考图编码，
**尺寸和构图一起继承**。而三视图负向词（`MULTI_FUSION_NEGATIVE`）只在多人场景注入
（`main.py:15478` 单人早退），单人角色卡完全没压制。

修复（`role_card` 配置加两个开关，默认都开）：
- **`force_own_size`（不跟参考图尺寸，默认开）**：命中角色卡时强制 `custom_size=True`
  → 采样走 EmptyLatentImage（工作流自己的尺寸），不再继承参考图 latent。
  工作流没配默认宽高时用 832×1216 竖版兜底（不拒绝出图）；工作流没有尺寸开关时
  日志明确提示该项不生效（需在编辑页打开「尺寸开关」）。
- **`anti_sheet`（防止照搬三视图，默认开）**：命中角色卡时自动往 negative 追加
  `character sheet, multiple views, three views, turnaround, split screen, comic panels,
  三视图, 多视图, 分栏, 设定板`——单人场景也压制（不走多人早退分支）。

验证：`test_role_card`（强制尺寸/竖版兜底/反三视图/无开关提示守卫）、
`test_config_groups`、`test_self_methods_defined`、三套尺寸测试（`test_draw_size_decision`
800 组 / `test_orig_size_guard` / `test_size_helpers`）全过，编译通过。

## v8.5.3（角色库命中不再让用户发参考图：加 LLM 请求 hook）

现象（用户实测截图）：
- 用户说「来一张曳尔沐近景特写」→ bot 先查 LoRA / Danbooru 说"没找到"，**没先查角色库**；
- 用户说「角色库呢」→ bot 查到"角色库里有曳尔沐，有主参考图"，却回
  "**图生图需要你先发一张参考图给我**"——主参考图就在库里，插件会自动读取，根本不用用户发。

根因：光靠工具 docstring 强调，LLM 仍会（1）跳过角色库先查别的、（2）按常识推断
"图生图=用户要发图"。说了两遍它都不听，必须上机制。

修复：
- **新增 `on_llm_request` hook `_inject_role_card_hint`**：用户消息命中角色库且有主参考图时，
  直接往本次 LLM 请求的 system_prompt 注入事实——「角色库里有该角色、已绑定主参考图、
  插件出图时自动读取、**不要问用户发参考图/图片/截图、不要自己传 image、直接调
  comfyui_draw**，prompt 只写画面不写角色标签」。不依赖 LLM 主动调工具，每轮只在命中时
  注入一句，角色库读取有 60s 缓存，成本可忽略。
- `comfyui_draw` 查找链：`comfyui_role` 提为**绝对第一步**（连 LoRA/danbooru 都不许先查），
  并加「命中且 has_ref=true 就直接画、绝不问用户要参考图」。
- `comfyui_role` 工具 docstring 与**返回文本**同步改为明确语气：参考图已存在库里、
  自动读取、不要让用户发图。

守卫：`test_role_card` 加「不引导用户发参考图」「存在角色库命中 hook」两条。
全量测试（含 self 方法守卫 275 调用）+ vite 构建通过。

## v8.5.2（图生图提示词：不再写角色 tag，画面要写具体）

现象：用户点名角色的图生图，LLM 生成的提示词是
`elyms (neverness to everness), neverness to everness, 1girl, solo, upper body portrait,
side view, looking at viewer, gentle smile, ...`——既塞了角色名/作品名/角色 tag（多余，
主参考图已锁定形象），画面又干瘪（`simple background` / `soft lighting` 这类空话）。

根因（我的自相矛盾）：v8.4.1 按用户要求把 `tags_en` 注入全撤了，但 v8.5.0 加
`comfyui_role` 时又把「命中就把 tags_en 填进 prompt」写回工具说明 + `comfyui_draw`
查找链 + 工具返回文本 + skill 文档——LLM 照做就又写角色 tag 了。

修复（四处一起改，口径统一）：
- `comfyui_draw` 查找链：查角色库只为「确认角色在库里」，命中后**禁止把角色名 /
  作品名 / tags_en 写进 prompt**；形象由主参考图锁定，LLM 只写画面内容。
- `comfyui_role` 工具 docstring + **返回文本**：不再回传 `tags_en`（LLM 看到就抄），
  改为提示「不要把角色名/作品名/角色标签写进 prompt，只写画面内容，越具体越好」。
- `comfyui_img2img` docstring 加同样的角色卡场景约束。
- `skills/comfyui-draw/SKILL.md` 同步。
- **画面丰富度**：细节密度一节新增「角色卡图生图」专条——外观交给参考图后，动作/场景/
  光影/构图更要写具体：不写 `looking at viewer / gentle smile` 就完事，写清手在做什么、
  身体朝向、具体地点与物件、光源方向与质感、景深；禁 `simple background` / `soft lighting`
  这类空话。标签系 15~25 个具体标签，自然语言系 2~4 句有画面感的整句。

守卫：`test_role_card` 新增三条——不得再出现「把 tags_en 填进 prompt」引导、必须明确
禁止写角色 tag、必须强调画面具体。全量测试 + vite 构建通过。

## v8.5.1（修 comfyui_role 搜不到角色：多词匹配 + OR 回退）

现象：角色卡页能搜到「曳尔沐」（异环，有主参考），但 bot 查角色库说没有。

根因（两条，都可能）：
1. `role_card.search_roles` 用**整串子串匹配**——LLM 把「异环 曳尔沐」这种
   「作品名 + 角色名」拼成 keyword 时，整串在库条目里不存在 → 返回空。
2. `comfyui_draw` 的 docstring 只说"查找链"，LLM 可能**不实际调工具**就自行
   判断"角色库里没有"（它并不知道库里有什么），直接走第 5 步"不出图"。

修复：
- `search_roles` 改为**多词 AND**（空格分隔、每个词都命中、顺序不限），
  与 `nai_codex` 搜索口径一致；工具 docstring 的 keyword 说明补「异环 曳尔沐」
  这类组合词用法。
- AND 无结果且关键词含多个词时，自动 **OR 回退**（任意一个词命中即返回，
  标"部分匹配"）——防止作品英文名+中文角色名混传时某个虚词导致严格 AND 落空。
- "没找到"返回文案改为提示「换个更短关键词（只用角色名或只用作品名）再查」。
- `comfyui_draw` 查找链开头加硬约束：**不许凭自己知识判断角色库里有没有，
  必须实际调 comfyui_role 确认，即使觉得是冷门角色也不许跳过直接说没找到**。
- `comfyui_role` 加查询日志 `【LLM工具·角色库】 关键词=... 库中共 N 个`，
  复现时可从日志确认工具是否被调用、传了什么关键词。

验证：`test_role_card`（多词 AND / 组合词顺序无关 / OR 回退 / 守卫）、
`test_llm_tool_docstrings`、`test_self_methods_defined`、`test_static_lint` 全过，
vite 构建通过。

## v8.5.0（新增 comfyui_role：让 LLM 能查角色库）

现象：用户让 bot 画某作品某角色，bot 回「这个角色在标签库里没找到…角色卡我看不到啊，
你把角色卡内容贴给我」。根因：v8.0.0 删自建角色卡时删掉了 `comfyui_character` 工具，
但没给 LLM 替代入口；`comfyui_draw` 的 docstring 又引导「先查 LoRA → 查 danbooru →
都没有就说没找到」，LLM 完全不知道角色库的存在。

修复（恢复「按需查卡」契约，数据源换成老婆插件角色库）：
- **新 LLM 工具 `comfyui_role`**（只读）：`keyword` 按角色名 / 别名 / 作品 / tags_en
  查角色库，`limit` 控条数。返回 name / aliases / series / tags_en / has_ref，
  **不暴露主参考图本地路径**。底层走 `role_card.load_ref_map`（waifu.v1 契约 + 60s 缓存
  + 失败降级），新增纯函数 `role_card.search_roles`。遵守 `enable_llm_tools` 开关。
- **`comfyui_draw` 查找链加第 1 步**：点名角色/作品时**先调 `comfyui_role`**；
  明确写入「用户说'角色卡里有'就是让你调它，绝不要说'角色卡我看不到'」；LoRA 退到第 2 步、
  danbooru 第 3 步，全不命中才说没找到。`comfyui_img2img` 相关引导同步。
- `skills/comfyui-draw/SKILL.md` 里过时的 `comfyui_character` 文案改成 `comfyui_role`。

链路：用户说「画 XX 角色的图」→ LLM 调 `comfyui_role` → 拿到 tags_en 填进 prompt →
`comfyui_draw` 出图 → 命中角色名时插件自动走主参考图图生图 + 强制工作流。

验证：`test_role_card`（含 search_roles 与工具守卫）/ `test_llm_tool_docstrings`
（comfyui_role 2 参数 schema 正确）/ `test_self_methods_defined` / `test_static_lint`
全过，vite 构建通过。

## v8.4.2（紧急修复：v8.0.0 误删的两个 MOSS 方法）

**线上报错**：`AttributeError: 'ComfyUIDrawPlugin' object has no attribute
'_looks_moss_layout'`（`llm_draw` 工具执行异常）。

**根因**：v8.0.0 删自建角色卡时，把紧邻的 MOSS 图像布局通用方法
`_looks_moss_layout` / `_rescale_moss_layout` 一并误删了——它们与角色卡无关，
是 MOSS JSON Layout 的结构保护（提示词是布局 JSON 时跳过标签系扩写/前缀，
并按实际出图尺寸缩放 bbox）。但 `_do_draw` 里 8 处仍在调 `_looks_moss_layout`、
1 处调 `_rescale_moss_layout`，运行时必崩。pyflakes 只查未定义名，查不到
`self.xxx` 这种实例属性，所以之前的静态检查全过也没发现。

**修复**：从 v8.0.0 删除前的版本原样恢复这两个方法（docstring 里"角色卡锚点"
措辞改为中性），放在 `_is_moss_image` 与 `_rewrite_to_moss_llm` 之间。

**守卫**：新增 `tests/test_self_methods_defined.py`，用 AST 对比「`self._xxx(...)`
调用」与「类里 `def xxx`」，跑一遍即发现悬空调用。当前 275 个调用全部有定义，
确认没有其它误删。

验证：`py_compile` + 新守卫 + `test_refine_fallback` 全过。

## v8.4.1（撤销角色标签注入：参考图已经锁定外观）

用户纠正：角色卡链路**已经用了主参考图做图生图**，角色外观由参考图锁定，再注入
`tags_en` 是冗余、甚至会和参考图打架。因此：

- **完全撤销 v8.4.0 的「想画面结合角色标签」**：`ai_imagine` / `POST /studio/ai_imagine`
  / `aiImagine` / `PromptPanel` / `StudioView` 的 `role_tags` / `roleTags` 通路全部移除，
  「🎲 想画面」回到纯粹的「一句想法 → 完整提示词」，不带任何角色标签。
- **`auto_tags` 默认改为 `false`**：命中角色卡时不再把 `tags_en` 追加进提示词
  （schema 默认值与 `main.py` 读取默认值都改；老配置缺键时也默认关）。
  仅当用户手动打开该开关时才注入——用于「不走参考图、纯文字出图」的边缘场景。
- 角色卡链路的核心不变：命中角色 → 强制工作流 + 主参考图图生图。

验证：`test_imagine_translation`（回到 17 项）/ `test_role_card` / `test_config_groups`
全过，vite 构建通过。

## v8.4.0（在线生图「想画面」结合角色卡生成提示词）

需求：在线生图选了角色卡后，只想输入一句「想画的画面」，让 AI 生成完整提示词，
且要保留角色的固有外观（角色卡 tags_en）。

复用已有的「🎲 想画面」（`studio_api.ai_imagine`，一句想法→完整提示词、按底模
格式输出、同次产出中文译文），加一条可选的 `role_tags` 通路：
- `ai_imagine()` 增 `role_tags: str = ""`；非空时在创作 prompt 里追加
  「【角色卡·必须体现】」段落——这些标签是角色身份事实，要求逐字保留、不得
  改写/遗漏、不得新增冲突外观，并围绕它们构思动作/场景/氛围。
- `POST /studio/ai_imagine` 透传 `role_tags`。
- 前端：选角色卡时把该角色的 `tags_en` 存进 `roleTags`；`PromptPanel` 增 `roleTags`
  prop，`runImagine` 透传给 `aiImagine(hint, workflow, detail, roleTags)`。
- 不传 role_tags 时行为完全不变（无角色卡段落），兼容旧调用。

链路：角色卡页详情抽屉「用这个角色生图」→ 在线生图（提示词已插角色名、roleTags
已就位）→ 输入一句想法 → 点「🎲 想画面」→ 生成的提示词保留角色外观标签 →
出图时再走角色卡链路（强制工作流 + 主参考图）。

验证：`test_imagine_translation` 20 项全过（含 role_tags 进入 prompt / 逐字保留要求 /
无角色卡时兼容），vite 构建通过。

## v8.3.0（角色卡页：局部滚动 + 详情抽屉）

UI 修正（用户反馈）：
- 滚动区域改为**只有内容区**：标题 / 统计卡 / 工作流面板 / 筛选工具栏固定在顶部，
  只有下方的头像墙 / 卡片 / 列表随内容滚动（之前整页一起滚，筛选工具会滚没）。
- 卡片视图**去掉分页**（全部展示）与**提示词展示**（tags_en 不再堆在卡片上，改到详情看）。
- 列表视图头像缩小（36px → 24px）。

新功能：点击角色（头像 / 卡片 / 列表行）打开**详情抽屉**，展示：
- 立绘大图 + 头像圆图；角色名 / 作品 / 别名；
- 主参考图状态（已绑定可参与生图 / 缺失不参与）；
- `tags_en` 拆成标签展示；
- 「用这个角色生图 →」按钮：跳在线生图页并带 `?role=角色名`，StudioView 读取该参数
  自动选中角色、把名字插入提示词，出图即走角色卡链路（强制工作流 + 主参考图）。

验证：vite 构建通过。

## v8.2.2（角色卡页加作品筛选）

工具栏新增「作品」下拉：从角色数据里提取所有作品名去重排序，可搜索、可清空；
与搜索框、主参考筛选、三视图（头像/卡片/列表）组合生效。作品筛选变化时卡片视图
页码归 1。vite 构建通过。

## v8.2.1（角色卡页：改成头像/卡片/列表三视图，默认头像墙）

用户纠正：之前 v8.2.0 做的是「卡片 / 列表」两种视图，理解错了——要的是和老婆插件
一样的**三种视图**：头像 / 卡片 / 列表，默认头像视图。本次改对：

- 切换控件改 `n-radio-group`（头像 / 卡片 / 列表），默认值 `avatar`。
- **头像视图（默认）**：圆形头像墙，照搬老婆插件的交互——`auto-fill minmax(76px)`
  网格、圆形头像、无头像时彩色首字母兜底、悬停头像上浮放大并浮出「名字 + 作品」
  气泡、右下角小圆点标主参考有无（绿=有/红=缺）。
- **卡片视图**：竖版封面改 7:12（同老婆插件），头像圆形叠左下角，信息行定高保证
  卡片等高；12 张/页，筛选变化自动回第一页。
- **列表视图**：保持 n-data-table + 头像列 + 分页，不变。
- 三视图共用同一套搜索 / 主参考筛选 / 统计卡 / 工作流面板。

验证：vite 构建通过。

## v8.2.0（角色卡页 UI 重做：卡片/头像/立绘/筛选/滚动）

用户反馈角色卡页不好看、利用率低、列表被截断、缺头像/立绘展示与筛选。整页重做：

- **双视图**：卡片视图（`auto-fill minmax(180px)` 自适应网格，立绘做封面、
  头像圆形叠角、主参考状态角标）+ 列表视图（带头像列的表格，分页 10/20/50）。
- **滚动修复**：整页改 flex 布局，内容区 `flex:1 + overflow-y:auto`；列表用
  `n-data-table` 分页（之前被父容器高度截断、分页不可见的问题一并解决）。
- **筛选**：搜索框（名字/别名/作品/标签）+「全部 / 有主参考图 / 无主参考图」下拉筛选。
- **统计卡**：角色数 / 有主参考 / 缺主参考 / 有头像，四个数字一目了然。
- 工作流面板保留并可配置（上次已加）。

依赖老婆插件 **v0.71.13+**：其 `waifu.v1` 契约 1.1 在 `main_ref_map` 的每个角色
增补 `avatar_thumb` / `portrait_thumb`（缩略 data URL，路径白名单 + 带缓存）。
Anima 两条 WebUI 通道的 `role-card/roles` API 同步透出这两个字段。
缩略图随契约返回（内嵌页/独立页/跨机器都能显示，不依赖对方 HTTP 路由可达）。

验证：`test_role_card` 通过、py_compile 通过、前端 vite 构建通过。

## v8.1.0（角色卡正名 + 页面配置工作流 + 在线生图两个 bug）

用户反馈四点，逐条处理：

1. **正名**：全局「老婆角色链路」→「角色卡链路」，不分性别（后续会有男角色）。
   配置键 `waifu_role` → `role_card`、模块 `waifu_role.py` → `role_card.py`、
   WebUI 页 `RoleCardView`、路由 `/role-cards`、API `/role-card/roles`、测试与文档
   同步改名。**契约标识 `waifu.v1` / 插件名 `astrbot_plugin_moe_waifu` 保留**
   （那是老婆插件的真实标识，不是本插件的功能命名）。
   ⚠️ 若你已在 v8.0.0 配过 `waifu_role`，升级后需在新「角色卡链路」组重填一次。
2. **角色卡页面可配工作流**：页面顶部新增「角色卡工作流」面板，下拉列出所有启用
   工作流（图生图 / 多参考图排前），可直接选并保存，与「配置 → 角色卡链路」两处同步。
   保存时提交完整配置块，避免浅覆盖丢字段。
3. **在线生图两个 bug 修复**：
   - 切换工作流后旧 LoRA 残留：`StudioView` 的 watch 原本不清空 loraSel、只按底模
     做减法，同底模切换时旧工作流自带 LoRA 全部存活。改为先移除「旧工作流自带且
     新工作流不自带」的项，再按新工作流重建。
   - 禁用 LoRA 显示勾选：`studio_api.overview.bound_loras` 原本只返回 name/weight、
     丢了 enabled；前端无条件勾选。后端补透 `enabled`，前端自动勾选时跳过 `enabled=false`。
     同时修正 `main._loras_of` 里 `bool(l.get("enabled", False))` 的默认值——旧格式
     `loras` 无该字段时会被误判为禁用，改为默认 True（与 `_parse_loras_text` 一致）。
4. **在线生图页面可测试角色卡**：提示词区上方新增「🎭 角色卡」快速选择条，列出有
   主参考图的角色；选中即把角色名插入提示词，出图时自动触发角色卡链路（强制工作流
   + 主参考图）。角色资料与状态仍到「角色卡」页看。

验证：`test_role_card` / `test_prompt_boost` / `test_refine_fallback` /
`test_static_lint`（pyflakes）/ `test_module_lists` / `test_config_groups` /
`test_llm_tool_docstrings` 全过；前端 vite 构建通过。

## v8.0.0（角色卡重构：删除自建库，改用老婆插件角色 + 主参考图）

**重大架构变更（主版本升级）**：彻底移除插件自建角色卡子系统，角色资料统一来自
「萌萌今日老婆」插件（需 v0.71.12+）。解决「旧模型不认识新角色、文生图画不出，
但给参考图走图生图就能画对」的问题。

**删除（自建角色卡全链路）**：
- 模块 `character.py` / `character_store.py`（character.db 三表）；`/角色` 指令与
  `comfyui_character` LLM 工具；WebUI 角色卡页与 `character/*` API（两条通道）；
  相关配置块 `character_card` 与 `prompt_boost.guard_appearance`；专用测试与文档。
- 设定板 / MOSS 里"喂卡片资料给 LLM"的逻辑、外观护栏、多角色身份锚点的卡片来源
  一并移除；相关 docstring 清理干净，不再诱导模型调用已删除的工具。
- **注意**：升级后旧的 `data_dir/character.db` 与 `characters/` 目录不再被读写（残留可手动删）。
  角色设定板 skill（`skills/character-sheet/`）保留，它是独立提示词规范，不是卡片库。

**新增（老婆角色链路）**：
- 模块 `waifu_role.py`：经 `context.get_registered_star("astrbot_plugin_moe_waifu").star_cls.api`
  读 `waifu.v1` 契约（`main_ref_map()`），带 1 分钟缓存；契约缺失 / 版本不符 /
  status!=ok 一律安全降级为普通出图。只取 `strategy.ref`（主参考），**不碰** refs 资料库 / 立绘 / 三视图。
- 文本命中（用户消息 + 提示词，角色名 / 别名，长名优先）→ 强制用配置的工作流
  （优先级高于会话固定工作流）+ 主参考图做图生图 + 追加 `tags_en`。
- 配置 `waifu_role`：总开关 / 工作流（名称或 base_id）/ 优先级（默认角色卡优先；
  LoRA 优先时命中 LoRA 走常规工作流选择、不走角色卡）/ tags 注入开关。
- WebUI 新增「老婆角色」页（只读）：角色列表 + 主参考图绑定状态；**无主参考图的角色
  明确提示且不参与生图**。新增 `waifu/roles` API（两条 WebUI 通道都支持，refresh=1 清缓存）。

**验证**：`test_waifu_role`（契约降级 / 命中 / tags / 接入点）、`test_prompt_boost`、
`test_refine_fallback`、`test_static_lint`（pyflakes 无未定义名）、`test_module_lists`
（磁盘/热重载/打包三方一致）、`test_config_groups`、`test_llm_tool_docstrings` 全过；
前端 vite 构建通过；全仓 grep 自建角色卡引用清零（除 CHANGELOG 历史）。

## v7.16.0（提示词优化一键总开关）

需求：用户希望一键关闭整个提示词优化，而不是分别去关画质前缀 / 扩写 / 外观护栏三个开关。

新增 `prompt_boost.enabled` 总开关（配置页「提示词优化」组第一项，默认 `true`）：
- 关掉后**三项全部停用**：不补画质前缀、不调 LLM 扩写（省 3~8 秒）、不做外观冲突剥除，
  提示词原样提交给工作流 / 平台。
- **角色卡锚点注入不受影响**——它由「角色卡片」自己的 `enabled` 开关控制，
  两个功能独立，不会误伤。
- 实现上一处覆盖全链路：`_prompt_boost_cfg()` 在 `enabled=false` 时强制把三个子开关
  置 False；ComfyUI 主链路 / 平台链路 / LoRA 链路凡是读这三个开关的地方自动全关。
  另在 `_boost_positive` 与 `_guard_appearance` 总入口各加一道「一票否决」，
  防止将来有调用方直接传原始 cfg dict 绕过。
- 老配置没有 `enabled` 键 → 默认 `true`，升级后行为完全不变。

守卫：`test_prompt_boost.py` 新增「总开关一键关闭」测试——老配置兼容、关掉后三项全关、
总入口原样返回不调 LLM、外观护栏在外部强制传全开 cfg 时也不生效。

验证：`test_prompt_boost` / `test_prompt_guard` / `test_refine_fallback` /
`test_config_groups` 全过。

## v7.15.1（提示词优化整改：画质前缀与外观护栏两个真 bug）

用户反馈「提示词优化感觉有问题」。审查整条链路（画质前缀 / LLM 扩写 / 外观护栏 /
第三方改写）后，确认并修复两个确定的功能缺陷：

- **画质前缀配置被架空**：`_rewrite_to_anima_llm` 的 LLM 提示词里把
  `masterpiece, best quality, ultra-detailed...` 写死成「必须固定加」。后续
  `ensure_quality_prefix` 检测到已有 masterpiece 就不再补 → `quality_prefix` 开关关不掉、
  `quality_prefix_custom` 永远不生效、pony 底模拿不到 `score_9`、NAI 拿不到
  `best quality`，且与「扩写时不要写画质词」的指令自相矛盾。改成让 LLM 不写画质词，
  统一交给 `ensure_quality_prefix` 按底模风格 + 用户配置补。一处改动修掉四个症状。
- **外观护栏放行太窄**：`main.py` 的 `_APPEARANCE_CHANGE_RE` 只认「改成/换成/染成」，
  漏了「剪短/留长/加猫耳/去掉/脱下/dye/cut hair」；`prompt_guard.appearance_change_intent`
  的宽版正则这些全认，但只用在了 LoRA 链路。结果用户说「把头发剪短」时，护栏把 AI
  写的 `short hair` 当冲突剥掉，违背「用户明确改外观时放行」的承诺，且两条链路结论不一致。
  出图主链路改为两个正则取并集（语义 = 宽版），与 LoRA 链路统一。

守卫：`test_prompt_boost.py` 新增「LLM 改写不硬编码画质前缀」与「剪短头发/加猫耳/
脱下外套/dye 都放行」用例，防复发。

另发现但未改（需用户确认，属功能不完整而非 bug）：
- `enhance_only_tag_family=false` 时 `_enhance_prompt_llm` 的 `style` 形参未使用，
  仍输出英文 Danbooru 标签塞给自然语言底模；且 `keeps_original_tags` 要求原文逐字保留，
  纯中文短描述扩写后必被放弃。改动牵扯校验口径，触发面窄（用户主动关才触发），
  本次不动，留待确认。
- `third_party_llm_refine=false` 的 hint 说「不调 LLM」，但实际仍会走 `enhance_llm`
  扩写（CHANGELOG 表明两者是独立开关）——文案与实现不符，非功能 bug。
- 平台链路（NAI/OpenAI）不做短描述扩写，hint 未说明——设计缺口。

验证：`test_prompt_boost` / `test_prompt_guard` / `test_refine_fallback` 全过；编译通过。

## v7.15.0（配置页整理：全量重排分组 + 搜索）

需求：用户反馈配置项多而杂、找不到东西。核对 62 个顶层键后确认：看似重复的键
（四个默认工作流 = 动漫/真人 × 文生图/图生图；三个超时 = ComfyUI/平台/封顶）
其实语义各异，删了会丢功能，故本次**不动 schema、不动后端**，只重做界面。

分组重排（18 组 → 14 组，按「出图前 → 出图过程 → 权限数据 → 系统网络」心智顺序）：
- 拆散原来塞了 18 项的「出图行为」大组 →「超时与队列」(8) +「消息与回执」(8)。
- 合并近义组：「服务器与模型」+「工作流列表」→「服务器与工作流」；
  「AI 对话与 LLM」+「AI 对话自动出图」+「force_draw」→「AI 对话出图」；
  「提示词丰富化」+ third_party_llm_refine/llm_rewrite_timeout →「提示词优化」；
  「权限」+「撤回」→「权限与限额」；「网络与代理」+「WebUI 服务」→「网络与 WebUI」。
- 每个键只出现一次；守卫 `test_config_groups` 新增「重复键」检查。

配置查询（新增）：
- 顶部搜索框，按「中文标题 + 字段名 + 说明 + hint 全文」实时过滤，多词空格分隔
  = AND 匹配；输入即自动展开所有命中分组、显示「找到 N 项」，一键清空。
- n-input 的 clearable 会把值清成 null，统一用 `searchText` computed 归一化，
  避免 `null.trim()` 崩溃。
- 运行时按 schema 原文拼搜索文本，以后新增配置键无需改搜索代码。

顺带修复：深链 `?group=尺寸比例预设` 从 v7.0.19 起就是坏的——调用方传的名字
「尺寸比例预设」与真实分组名「尺寸比例预设与上限」精确匹配不上，点「编辑预设 ↗」
从来没跳成功过。加 `GROUP_ALIASES` 别名表兼容所有旧名，深链与分组改名解耦；
守卫新增「别名目标必须是真实分组」+「调用方传的名字可解析」两条检查。

兼容性：纯前端改动，配置项一个没删、后端一个字没动，老配置完全不受影响。

验证：vite 构建通过、配置分组守卫 5 项全过（键全覆盖 / 无幽灵键 / 无重复 /
深链有效 / 内部键隐藏）、bundle 含新分组与搜索代码。

## v7.14.2（平台出图计入配额）

背景：v7.14.1 审查时发现第三方平台链路（NAI / OpenAI 等）的配额校验与记账不对称——
8437 对所有出图统一做 `_check_draw_limit`，但平台链路在 8494 直接 return，走不到
10329 的 `_record_draw_used`。结果是平台图**受限额拦截、却不消耗额度**：用户设「每天
10 张」后改用 NAI 就能无限出图，限额页统计也永远比真实出图数少。当时因涉及业务口径
未擅自改，本次按用户决定补上。

修复：平台链路 `_do_draw_nai_style` 在确认 `images` 非空（无图路径已提前 return）后、
进入发送循环前调用 `_record_draw_used(event)`，一次请求记一次，与 ComfyUI 主链路对齐。
记账点在 NSFW 拦截之前——配额记的是「已生成」的图（被拦截的也算生成过），与 ComfyUI
链路 `_record_draw_used` 的位置语义一致。`_record_draw_used` 内部无论 `draw_limit.enabled`
开关与否都记，限额页能显示真实数量；不想限制平台图请直接调整 `draw_limit` 配置，
而不是依赖这个记账漏洞。

守卫：`test_logic_guards.py` 新增 `test_platform_draw_records_quota`，防止记账点再被漏掉。

验证：编译通过、逻辑守卫（4 项）/ 第三方标志测试全过。

## v7.14.1（底层逻辑审查：修 3 个真 bug + 清 2 处死代码）

对数据层 / 出图主链路 / 兼容迁移三路并行审查后，交叉验证确认并修复以下问题。
这些是逻辑 bug 与冗余，不是新功能；口径有争议的一律未动（见文末）。

真 bug（已修）：
- **H2 崩溃**：`_do_draw` 里 `_resolve_workflow` 抛 ValueError（用户/LLM 点名了停用
  工作流、或未配置任何工作流）时，except 里的失败卡引用了尚未赋值的 `wf` →
  `UnboundLocalError`，用户看不到「已停用」友好文案而是直接异常。try 前补 `wf = None`
  （失败卡内部 `(wf or {})` 天然兼容）。
- **H1 宽度污染复发**：v7.11.10 修过「LoRA 权重写回宽度变量 w」的 bug，但 v7.13 又
  以 `for nm, w in (active_map or {}).items()` 的形式复发——Python 普通 for 的循环变量
  会泄漏到函数局部作用域，覆盖宽度 `w`，导致带 LoRA 出图的卡片尺寸 / 图库归档宽度
  变成 LoRA 权重（如 `1x1216`）。循环变量改 `_lw`；守卫 `test_active_lora_merge.py`
  扩展为同时拦「独立赋值」与「for 循环目标」（列表推导式有独立作用域、不误报）。
- **M1 平台结果卡死分支**：第三方平台链路（NAI/OpenAI 等）的 `_ok_sent` 只在 7820
  初始化为 False，从不置 True → 7984 的结果卡与「今日已出图」计数永久不可达。
  在该图通过 NSFW 拦截、确定发送前置 True。

死代码（已清）：
- `_decide_wait_timeout` 里注释自认无用、结果不参与返回的 `min(_calc, hard_cap)` 计算。
- `basemodel_store.find_by_id`（只是 `get` 的别名）与 `quota_store.delete_user_config`，
  全仓零调用，删除。

新增守卫 `tests/test_logic_guards.py`（wf 初始化 / _ok_sent 置位 / 死计算不复活）。

有意设计、未改（口径需用户确认，勿当 bug 改）：
- **M2 平台图不计配额**：8437 统一校验了配额，8494 平台链路 return 却走不到 10329 的
  记账点。但因为 NAI 等平台自身有计费，「平台图是否计入本插件限额」是业务口径，
  无明确注释佐证，留给用户定，本次不自改。
- 用户限额（quota_usage）与会话统计（gallery.db）两个「生图总数」口径不同，是预期行为。
- session key 三套口径、配额双轨、NSFW 远程判定等兜底，均有踩坑注释，保持原样。

验证：H1 守卫 / 逻辑守卫 / 超时决策（800 组随机）/ 卡片渲染 / 第三方标志 / 模块清单
全过；三个改动模块编译通过。

## v7.14.0（配置页分组隔离：内部键不再暴露给用户）

需求：配置页的分区由 `ConfigView.vue` 硬编码 `GROUP_META` 维护，没进表的键会掉进
兜底「其他」分区暴露给用户。用脚本比对 62 个 schema 顶层键后发现两类问题：
- `_size_presets_v2`（内部迁移标记）没进任何分区 → 掉进「其他」，用户能看到并可改；
- `nsfw_group_whitelist` 旧位置兼容键虽在「权限」组，但 schema 标了 `invisible`、
  前端却不读这个标记，仍会渲染给用户（v5.12.9 曾因同类问题把 permissions 埋进「其他」）。

修复（纯前端 + schema 标注，零后端风险）：
- `_conf_schema.json`：`_size_presets_v2` 补标 `"invisible": true`。
- `ConfigView.vue`：新增 `hiddenKeys`（HIDDEN_KEYS ∪ schema 里 invisible 的键），
  「其他」兜底分区与字段渲染两处都按它过滤——内部/兼容键彻底不再出现。
- 清理 HIDDEN_KEYS 里 `image_upscale` / `matting` 两个幽灵键（v7.0.0 已移除功能）。

关于「采样器 ov_* / default_* 并存、尺寸多维度」：核对后确认新版编辑弹窗已按 tab
（基础 / 提示词 / 尺寸 / 采样器 / 放大与清理 / 保存）分好组，旧工作流走独立的 legacy
线性表单，`ov_*` 与 `default_*` 本就不混排，**不存在需要隔离的混排问题**，故不改动。

新增守卫 `tests/test_config_groups.py`：保证每个 schema 键都有归宿、无幽灵键、
内部键已隐藏，跑一遍即发现漏归组（把「靠注释记着」变成自动检查）。

验证：守卫测试通过、前端 vite 构建通过（2937 modules）。

## v7.13.1（NAI 法典检索减重：缓存 + limit 夹紧）

需求：用户反馈 NAI 相关 skill 「有点重」。排查后确认真正的开销不在 SKILL.md
（nai-codex / nai-params 的 SKILL.md 根本不加载进 LLM，只随包分发给外部 Agent），
而在 `skills/nai-codex/search.py` 的检索实现：每次调用逐行重扫 4.84MB / 1.46 万条词库，
`scope=all` 要扫三个文件，无缓存无索引；且 `limit` 无上限校验，LLM 误传超大值会让
返回文本爆炸。本次只做零功能损失的性能与健壮性优化，不动词库数据与工具说明。

- 加 mtime 感知的解析缓存：按 (路径, mtime_ns, 大小) 缓存拆分后的行，词库文件被改动时
  自动失效重建；缓存上限 4 册，避免常驻内存无限增长。同一 scope 二次检索从磁盘重扫降为 0ms。
- `limit` 夹紧到 1~50、非法值回落 20，杜绝 LLM 误传超大值刷屏。
- 条目原名在缓存行里直接保留，检索结果与改动前逐字一致（西幻 / wlop / AND 匹配全验证）。

保留（属 NAI 生图能力本身，非冗余）：词库 TSV 三册、`llm_nai_codex` 工具说明、
两份 SKILL.md、main.py 里的 NAI 引导文案——这些要么进不了 LLM、要么是正确出图的必要引导。

验证：检索结果一致性 / limit 夹紧 / 非法值回落 / 缓存命中 / AND 匹配 5 项全过。

## v7.13.0（减法第二刀：移除剧情模式）

需求：剧情模式（主动推演引擎，仅私聊）自上线以来用户已不再使用，但它在代码里
占了相当体量——顶层 `story_store.py`、main.py 里 669 行推演引擎（含两个事件钩子）、
5 条 WebUI 路由 + 独立通道分派、一个 Vue 页面、一组配置与一套设计文档。本次整块移除，
给插件瘦身的同期降低维护面。

移除范围（全链路）：
- 配置：`_conf_schema.json` 删除整个 `story_mode` 配置块（顶层键 63 → 62）。
- 后端：`main.py` 删除剧情引擎全部方法（`_story_enter` / `_story_run_loop` /
  `_story_finish` 等）、`_on_story_message` / `_on_story_llm_response` 两个钩子、
  出图主流程里的剧情图片关联、初始化段的 `StoryStore` 实例化、reload 列表项；
  删除 `story_store.py`（连同 `story.db` 生成）。
- WebUI：`webui_api.py` 删除 5 个 handler + 5 条路由；`standalone_webui.py` 删除
  `_api_story` 与 `/story/*` 分派分支（双通道保持同步）。
- 前端：删除 `StoryView.vue`、路由 `/story`、菜单项、配置页「剧情模式」分组。
- 测试与文档：删除 `tests/test_character.py` 的剧情裁剪段、`docs/story-mode-design.md`，
  修正 `test_character_webui.py` 的路径样例与撤回文档、README 的剧情章节/模块清单。

刻意保留（不要误伤）：
- 分享 WebUI（`share_webui` / `token_store` / ShareView）：其「世界」页走的是图库
  `image_store.world_list`，与剧情数据零耦合，完全不受影响。
- `main.py` 的 `_record_agent_draw_tokens`（token 统计钩子，紧邻剧情钩子之后）、
  `get_webui_api_class` 热更新兜底机制、`_send_image_with_recall` 撤回发送：均保留本体，
  仅把注释里的剧情字样改中性。
- 旧工作流页、角色卡、NAI、图库等全部在用功能未动。

升级注意：旧数据目录里若残留 `story.db`，插件不再读写，可手动删除（不影响任何功能）。

验证：`test_module_lists`（磁盘/热重载/打包三方一致）、`test_character`（95）、
`test_character_webui`（109）全过；四个后端模块语法编译通过；全仓源码零剧情引用残留。

## v7.12.2（减法第一刀：清理旧控制台与漫画残留）

需求：插件长期「只增不减」，仓库里积了一批已移除功能留下的死文件和过期文案，
用户维护时容易误以为这些功能还在、也可能被旧控制台页面误导。本次先做零风险的
清理，不动任何仍在使用的功能（旧工作流条目、角色卡、分享、剧情等全部保留）。

清理项（均为无引用 / 无读取的死代码）：
- 删除 `pages/anima-console-vue-legacy/` 整套 Vue 重构前的旧控制台静态页（app.js / index.html / styles.css / _page.json），
  `metadata.yaml` 同步移除旧版页面注册；`webui_api.py` 模块文档、`build_zip.ps1` 旧页版本号注入分支一并删除。
  注意：WebUI 内「旧版工作流」页（`/workflows-legacy`，手填节点 ID 的老工作流条目）**不受影响**，
  它属于新版 Vue 控制台，仍在用。
- 删除 `docs/comic-meme-design.md`：漫画/表情包功能已于 v7.0.0 全线移除，该设计文档从未落地实现。
- 删除 `main.py` 中「用户明确要清晰大字时建议改用 /漫画 指令」的过期文案——该指令已不存在。
- 删除 `_conf_schema.json` 中 `gallery.cross_session`：自 v4.3.0 起图库按会话隔离后该开关已失效，
  全仓无任何读取点；README 同步移除「表情包·漫画」类型筛选的过期描述。

刻意保留（有兜底语义，删了会改变行为）：
- `_size_presets_v2` 与顶层 `nsfw_group_whitelist`：仍承担旧配置迁移读取。
- `FeaturesView.vue` 的 `image_upscale` / `matting` 旧配置折算：老用户升级仍依赖。
- `webui_api.py` 的 `handler is None` 热更新兜底：防旧版类缺方法。

验证：schema JSON 合法（63 顶层键）、`main.py` / `webui_api.py` 语法编译通过、lint 无新增错误。

## v7.12.1（NSFW 远程判定转正：默认内置本地检测、升级无感，实验性开关 + TODO）

背景：远程 NSFW 判定（TaskHub / nsfw-check，Blue-Eye 主判）此前一直是工作区未提交
的 WIP，每次发版都要临时隔离它的代码，既麻烦又有误操作风险。本次把它**正式纳入版本**，
并以「默认关闭、升级无感」的方式交付，后续不用再规避。

默认行为（关键）：
- `gallery.nsfw.remote_mode` 默认值从 `auto` 改为 `local`——始终用内置 open_nsfw 检测，
  与 v7.12.0 及之前完全一致。**用户升级后什么都不用配，行为不变。**
- `local` 模式下 `_remote_nsfw_verdict` 恒返回 None，`_detect_nsfw` 走本地检测；
  图库 images 表新增的 5 列（nsfw_remote_level / nsfw_remote_score / diverge /
  review_status / review_auto）恒为 NULL，不影响任何现有查询。
- 想尝鲜的用户可手动切到 `auto`：**仅当中转站往 ComfyUI history 注入 nsfw 结论时**
  才用远程判定，没注入则自动回退本地。

明确标注为实验性：当前版本**没有人工复核后台**——远程判为 `review` 的图会写
`review_status=0`，但图库不会隐藏、也不进复核队列；三级分数门槛、双分歧对照、
展示策略、迁移脚本均未完成。完整方案与剩余待办已写入
`docs/TODO-审核与NSFW展示策略.md`（顶部「当前进展」小节），待 nsfw-check 服务稳定、
插件主线排期空出后再按第 8 节分阶段补齐。在此之前 `auto` 仅供内部验证。

- 新增 `tests/test_nsfw_remote_mode.py`（16 项：默认 local / auto 降级 / 列定义 ），全过
- 既有会话卡片、会话归属、LoRA 宽度测试全绿；schema JSON 与 type 校验通过

## v7.12.0（会话卡片开关细分：出图卡 / 结果卡 / 失败卡 / 结果文字四类独立配置）

用户反馈：会话配置里的「发送信息卡片」功能没做全——全局有出图卡 / 结果卡 /
失败卡 / 结果文字四个时机，会话级却只有一个「允许 / 禁止」开关，无法分别控制。

问题（更深）：旧会话字段 `card` 实际上只在 `_card_would_send`（结果卡预判）里被
读取，而真正发卡的 `_send_draw_card` 完全不读会话配置——也就是说会话页那个开关
对绘制中卡 / 失败卡的真实发送几乎无效。

设计（已与用户确认）：
- 新增 4 个会话级三态字段 `card_drawing` / `card_done` / `card_fail` /
  `card_result_text`（NULL=跟随全局 / 1=允许 / 0=禁止），旧 `card` 字段保留兼容
  但不再在 WebUI 暴露；四类全未配时旧 card 仍作共享兜底，任一类单独配过即视为
  已迁移、旧 card 整体失效。
- 出图卡「跟随全局」对应全局总开关 `pre_draw_card.enabled`（全局无独立出图卡开关）。
- 全局总开关 `enabled` 仍一票否决、`scope=group` 私聊限制仍生效；会话级只覆盖
  各类卡的允许 / 禁止，不改门槛。

实现：
- `main.py`：新增统一判断 `_card_should_send(event, kind)`（门槛 + 会话覆盖 + 全局
  回落），`_card_would_send` 委托它做 state→kind 映射；`_send_draw_card` 改用它，
  让会话开关真正控制实际发卡；结果文字三处（主出图 / 放大 / 抠图）也改走它。
- `session_store.py`：加 4 列（含老库 ALTER 迁移）、白名单、`reset_config` 清空；
  单测验证写入 / reset / 老库补列。
- `webui_api.py`：`session_set` 白名单、`_session_row_score`、伪会话默认行、
  同群合并字段补齐全部补 4 字段。
- `SessionView.vue`：「发送信息卡片」从单个下拉改为四类独立三态下拉。
- 新增 `tests/test_session_card_switches.py`（19 项全过：门槛 / 覆盖 / 全局回落 /
  旧 card 兼容 / DB 读写迁移）；既有会话测试全绿。

## v7.11.10（成果图卡片修正：带 LoRA 出图时尺寸宽度显示成 1）

用户反馈：聊天成果图卡片「尺寸」胶囊的宽度总是显示成 `1`（如 `1×1216`），
不管实际出图尺寸是多少。不带 LoRA 的出图则正常。

根因：出图主流程里 `w` 在开头由 `_decide_draw_size` 赋成**宽度**，但后面
「补全 --名称 临时启用 LoRA」时又写 `w = active_map.get(cmd_name)` 把 `w`
复用成 **LoRA 权重**（通常 1.0）。只要本次 `active_map` 非空（点名了工作流
未预引用的 LoRA、从全局库补全），外层宽度 `w` 就被覆盖：
- 图库归档 `_real_w, _real_h = w, h` 读到被污染的 `w`（10002 行）；
- 结果卡「尺寸」`f"{_real_w or w}×..."` 也读到它（10363 行）。

宽度变量被 LoRA 权重污染是典型的局部变量复用——Python 无块级作用域，`w`
在函数内被二次赋值后，后续所有引用都拿到权重值。

修复：LoRA 权重改用独立变量 `_lora_w`（含兼容注释），不再复用 `w`；
`tests/test_active_lora_merge.py` 新增守卫——检查宽度赋值点到结果卡之间
没有任何对 `w` 的独立语句赋值。三项测试全过，`h` 赋值点也一并核实干净。

## v7.11.9（会话编辑修正：已固定的工作流在弹窗里开关显示关闭）

用户反馈：会话页列表里某会话的工作流标着「固定」，点开编辑弹窗后，「固定」开关
却是关着的——数据没错（保存后依然固定），纯粹是弹窗显示与列表不一致。

根因：后端 `pin_t2i` / `pin_i2i` 是数字 `1` / `0`；列表的「固定」标记读的是后端
算好的 boolean `wf_now_t2i.pinned`（`bool(sc[pin_key])`），显示正确。而编辑弹窗的
`n-switch` 裸绑 `draft.pin_t2i`，naive-ui 2.40 的 `n-switch` 默认 `checked-value=true`
是 boolean，数字 `1` 严格比较不等于 `true` → 渲染成关闭。

修复：`SessionView.vue` 两个 pin 开关显式声明 `:checked-value="1" :unchecked-value="0"`，
让数字 1/0 正确映射开/关；`saveEdit` 提交的 `d.pin_t2i ? 1 : 0` 与 TS 接口均无需改动。
`tests/test_session_group_fix.py` 新增静态守卫检查两处开关都带数字值声明，共 9 项全过。

## v7.11.8（会话重复再修正：同群双平台前缀分裂成两行，出图与额度各贴一条）

用户升级 v7.11.7 后反馈仍在：会话页同一个群出现两条，都是「群聊」、群号相同
（如 145326153），一条叫正确群名「星际机器人26届家校共育群」（出图 316 / 今日 9），
另一条叫群内某人昵称「Scum」（出图 0，但会话额度用量 16 / 1时 / 10天）。
发图后统计只更新正确群名那条，配置/额度却在另一条。

根因：同一 QQ 群经 aiocqhttp / qq_official 双平台接入时产生两条不同 origin：
- 图库统计 `history_stats` 走 `normalize_origin(group_id)`，固定拼
  `aiocqhttp:GroupMessage:<群号>` → 落正确群名那条；
- 出图登记 / 额度 / 配置走 `event.unified_msg_origin`，带原平台前缀
  （`qq_official:GroupMessage:<群号>`）→ 落昵称那条。
v7.11.7 的掰正只处理 `FriendMessage → GroupMessage`，不覆盖两个都是 `GroupMessage`
但前缀不同的情况。

修复：
- `main.py._session_umo_of`：已知群号的群 UMO 统一归一到联系人同步用的
  `aiocqhttp:GroupMessage:<群号>` 前缀，杜绝再产生第二条。
- `webui_api.session_list`：新增按 group_id 归并——同群多条并成一条，保留
  aiocqhttp 主行，统计累加、额度累加、配置逐字段补齐、名字取联系人快照群名；
  历史遗留的两行无需手动处理即可正确显示。
- `session_store.merge_group_sessions`：新增按群号归并方法，同步联系人时把副行的
  配置 + 额度并进主行再删副行，让额度限额判定 / 配置读取认准同一 origin。
- `tests/test_session_group_fix.py`：新增 3 项守卫（跨平台 UMO 归一 / 列表层双前缀
  归并 / 数据库层配置额度合并），含截图场景精确复现，共 8 项全过。

## v7.11.7（会话归属再修正：无联系人快照时群聊仍变「人名假私聊」、发图统计贴错行）

用户反馈续 v7.11.6：会话页同一个群仍出现两条——一条正确群名、一条群内某人昵称；
群里发图后出图数/工作流/最近活跃全贴到「人名那条」，正确群名那条始终是 0。

问题：v7.11.6 的群判定完全押在联系人快照 `known_group_ids()` 一个条件上，只要快照
为空或缺该群就整个失效：
- 没点过「同步联系人」/ 平台非 aiocqhttp（官方机器人走 qq_official，同步接口只认
  aiocqhttp）/ 同步失败 → `known_groups` 空集 → 群号仍被 `normalize_origin` 归一成
  `FriendMessage:<群号>` → 落进「非好友」，群名回落 `user_name`（触发者昵称）。
- `session_list` 按 origin 分桶，`GroupMessage:<群号>` 与 `FriendMessage:<群号>` 天然并存两条。
- v7.11.6 自愈清理拿 `user_id` 比对群号，但假私聊行的 `user_id` 写的是触发者 QQ
  （`get_sender_id()`），永远命中不了 → 历史脏行清不掉。

修复：
- `session_store.known_group_ids`：群号来源从「只有联系人快照」扩为「联系人快照 ∪
  sessions 表 `is_group=1` 的已登记群」，去掉对单一快照的硬依赖——主链路正常出图写入
  的真群行同样能作为判群依据。
- `session_store.known_group_names` + `history_stats`：新增群名判据，图库旧图 `group_id`
  为空、群号又不在快照里时，只要 `group_name` 命中已知群名仍判回群聊。
- `webui_api.session_list`：分桶前把 `FriendMessage:<已知群号>` 的假私聊行掰回
  `GroupMessage`（名字取快照群名、绝不留触发者昵称），stats 造行同样掰正，两条并成一条。
- `webui_api.session_sync_contacts`：自愈清理改为按 origin 里的 ID 比对群号（且只认
  FriendMessage 前缀），修掉「`user_id` 比对群号永远命中不了」的失效条件。
- `tests/test_session_group_fix.py`：新增 3 项守卫（无联系人快照 / 图库群名判据 /
  会话列表合并假私聊），连同既有 2 项共 5 项全过；`test_session_store` /
  `test_session_umo` / `test_session_isolation` / `test_module_lists` 全绿。

## v7.11.6（会话归属修正：外部插件出图不再把群聊变成「非好友」、群名不再被昵称覆盖）

用户反馈：在群聊 A（如「小叽大家族」，群号 1038800862）通过星语插件出图后，
会话页出现两处错乱——「群聊」里 A 的名字从群名变成用户自己的昵称「涟漪」
（头像/群号还是 A 的）；「非好友」里同时多出一条同名、QQ 写成群号的假私聊。
私聊记录正常。

问题：星语等外部插件以 `external=True` 调 `comfyui_draw` 时传入的是**合成 event**，
只有 `session_id` / `unified_msg_origin`，没有可用的 `get_group_id()` / `get_group_name()`。
两处独立缺陷叠加：
- `history_stats` 把图库记录的 `group_id` 直接取 `event.get_group_id()`，空值时
  `normalize_origin` 只看到 `session_id=群号` → 归一成 `FriendMessage:<群号>` →
  判私聊；该 ID 又不在好友快照里 → 落进「非好友」。
- `_session_remember_draw` 拿不到 `get_group_name()` 时回退到 `get_sender_name()`，
  `upsert` 用触发者昵称覆盖了联系人同步写好的群名（群号、头像都没变）。

修复：
- `session_store.py`：新增 `known_group_ids()` 读联系人快照群号集合；`history_stats`
  对「`group_id` 为空但 `session_id` 在群快照里」的记录用 `session_id` 作群号归一，
  历史脏数据无需迁移数据库即可自动归回群聊。
- `main.py`：`_session_umo_of` 把 `FriendMessage:<已知群号>` 纠正为 `GroupMessage`；
  `_session_remember_draw` 群名只认 `get_group_name()`，拿不到就留空（由 `upsert`
  保留已有群名），不再拿昵称兜底；主出图与平台出图写图库时 `group_id` 从统一 UMO 兜底。
- `webui_api.py`：同步联系人时自愈清理会话表里「`user_id`=已知群号、`is_group=0`」
  的历史假私聊行（群的真实会话已重新登记，图库/用户限额不受影响）。
- 新增守卫 `tests/test_session_group_fix.py`；`test_session_umo.py` /
  `test_session_store.py` 全过。升级后点一次「同步联系人」即可恢复被覆盖的群名。

## v7.11.5（会话页工作流展示修正：区分「上次实际使用」与「后续将用」）

用户反馈：会话页的工作流「不对劲」——需要看到「最后一次出图实际用的工作流」；
手动设置后续工作流、AI 对话动态切换、固定锁定三者要能并存。

现状问题：
- wf-chip 显示的是 `_wf_now` 算出的「后续将用工作流」，而非真实出图用的；真实值在
  图库 `images.workflow`，已聚合为 `recent_workflow/recent_i2i_workflow` 但前端没用。
- `_wf_now` 里 `mem.get(origin)` 拿 UMO 查纯 session_id 字典（v7.11.3 遗留 key 不匹配），
  「对话记忆」分支是死代码，退化成「全局默认」。
- `recent_workflow` 没按 is_img2img 过滤，最新一张是 i2i 时 t2i 位也被污染。

修复（功能语义保持：LLM 动态改写 wf_t2i、手动设置、pin 锁定均不变）：
- `session_store.history_stats`：`recent_workflow` / `recent_i2i_workflow` 按出图类型
  分开记录，互不污染。
- `webui_api._wf_now`：重写返回 `last_used`（图库真实上次用的）+ `name`（后续将用，
  优先级 固定 > 会话设置 > 对话记忆 > 全局默认）+ `source` + `pinned`；修复 mem 的
  key（UMO → 纯 session_id）。
- `SessionView.vue`：wf-chip 显示「文生图/图生图 · 上次：<last_used>」+ 固定角标，
  另加一行「后续：文生图「…」来源 · 图生图「…」来源」；编辑弹窗标题改「工作流」，
  加说明（留空=跟随全局且允许 AI 动态切换；选具体=手动指定但 AI 仍可改；固定=锁定），
  各框显示「上次实际使用」。

## v7.11.4（会话页：私聊区分好友 / 非好友，非好友单独成标签页）

用户反馈：私聊里混进了「出过图但不在好友列表」的会话（非好友 / 临时会话），
和真正的 QQ 好友挤在一起。希望做区分，或单独开个标签。

实现：
- `webui_api.py` 的 `session_list` 读联系人快照里的 `friend_items/group_items` ID 集合，
  给每条会话打 `in_contacts`：私聊 ID 在好友快照内 → true，否则 false；没有联系人
  快照（未同步/旧版本）时一律 true，不误伤。插件伪会话恒 true（不参与该分类）。
- `SessionView.vue`：「私聊」标签只显示在联系人快照内的好友；新增「非好友」标签页
  显示出过图但不在好友列表的私聊；「全部」标签按「群聊 / 私聊（好友）/ 非好友私聊 /
  插件来源」四组分区；会话行加「非好友」徽章，统计卡加非好友数量。

## v7.11.3（会话页三处修复：插件误判/重复、私聊群聊数量错乱、列表无滚动条）

用户 2026-11-19 反馈：同步联系人后会话页出问题——「插件」标签里出现大量重复的同名
插件（如「萌萌星语」把用过的群也算成插件）；私聊 151（语音插件只有 75）、群聊 25
（语音是 30）；列表没有滚动条，底部被截断。

根因（三套主键体系混用）：
- AstrBot 的 `event.session_id` 是**纯 ID**（`123456`），`unified_msg_origin` 才是完整
  UMO（`aiocqhttp:FriendMessage:123456`，源码 `astr_message_event.py:176-194` 实证）。
- 联系人同步写完整 UMO；出图登记 / 图库 / oplog 写纯 ID → 同一好友两行 → 私聊翻倍；
  纯 ID 经 `parse_origin` 解析不出群聊 → 群被判私聊。
- 插件身份写在 `user_id=plugin:<source>`，但 `history_stats` 拿 `session_id`（群号）当
  key → 用某插件出过图的群被标成插件（前端 `&& !is_plugin` 又把群从群聊页排除，
  30→25），同一插件在每个群各一条 → 重复。
- oplog 段 `setdefault` 凭空造会话，进一步放大私聊数。
- `.session-view` 无 `height/min-height/overflow` 高度链，被 App 的 `overflow:hidden` 裁掉。

修复：
- `session_store.py`：新增 `normalize_origin()` 把纯 ID / UMO / plugin: 统一到 UMO；
  `history_stats()` 插件记录固定按 `plugin:<source>` 聚合（与会话互斥）、普通记录归一
  到 UMO、oplog 不再 `setdefault` 新会话只补活跃时间。
- `main.py`：新增 `_session_umo_of(event)`（取 `unified_msg_origin`，缺失再按 group_id 拼），
  会话注册/限额/禁用/用量/固定工作流读写会话表全部改用 UMO；`g_session_workflow`
  内存记忆仍用纯 session_id（旧口径不动，避免影响 v5.13.6 的工作流切换链路）。
- `webui_api.py`：`session_list` 归一化历史纯 ID 行并按 UMO 合并去重；`is_plugin` 只由
  origin 前缀决定，绝不被图库统计翻转；联系人同步把 `{id,name}` 明细写进快照。
- `SessionView.vue`：插件判定加 origin 前缀兜底；补齐 `height:100% + min-height:0 +
  .session-list overflow-y:auto` 高度链，底部可滚动。
- 新增 `tests/test_session_umo.py` 回归测试（归一化 / 插件聚合 / oplog 不造会话）全过。

## v7.11.2（在线生图工作流标签：分隔符更醒目）

v7.11.1 加的圆点 `·` 分隔符太淡，用户反馈「工作流名和底模还是挤在一起、看不出边界」。
改为：分隔符用主题色 `var(--accent)` 的加粗竖线 `│`（font-weight 900）并在两侧各留
5px 空白；工作流名加粗（font-weight 700），底模/多参考胶囊也加粗并加上下内边距，
段间距重新分配。纯 `WorkflowPicker.vue` 渲染/样式调整，无行为变化。

## v7.11.1（会话页：私聊/群聊分区 + 头像；在线生图工作流标签加分隔符）

v7.11.0 会话页上线后三个体验问题：
1. 「全部」标签里私聊和群聊混在一起，看不出类型边界；
2. 会话头像没拉，只有首字母色块；
3. 在线生图页工作流下拉里「工作流名」和「底模名」之间没间隔，挤成一片。

修复：
- `SessionView.vue`：「全部」标签按「群聊 / 私聊 / 插件来源」分区展示（各带彩色标识条 +
  数量），其它标签仍是单一类型不分组；新增 `/avatars` 批量头像接口（后端 `AvatarCache`
  从腾讯 CDN 抓取、落盘 `data_dir/avatars/` 缓存 30 天、转 data URI；失败回退首字母色块），
  两条 WebUI 通道都已接通，顶部加「刷新头像」按钮。
- `WorkflowPicker.vue`：下拉选项各段之间加圆点 `·` 分隔符，底模名加截断避免挤压工作流名。

## v7.11.0（新增「会话管理」页：会话级固定工作流 / 限额 / NSFW / 卡片 / 启停）

需求（用户 2026-11-19 提出）：参考语音插件的会话页，给控制台加一个会话页面——
读取所有会话、分「全部 / 私聊 / 群聊 / 插件」四个标签；能看到每个会话当前用的工作流，
可手动设置并固定（文生图 / 图生图分开），固定后对话不能再改；再加会话限额、生图统计、
NSFW / 信息卡片开关与禁用（黑白名单具象化）；插件侧只看统计不提供固定设置。
原有用户维度的限额页保留不动。

实现要点：
- 新增顶层模块 `session_store.py`（库 `data/plugin_data/<插件>/sessions.db`，已同步
  `build_zip.ps1` 的 `$includeList` 与 `main.py` 的热重载列表）：`sessions` 表以 UMO
  为主键存覆盖配置，`session_usage` 表独立记会话级用量，`session_meta` 存联系人同步快照。
  所有覆盖字段为 NULL / 空 = 「跟随全局」，未配置的会话在出图链路里零行为变化。
- 出图链路接入（`main.py`）：
  ① `_resolve_workflow` 新增 `apply_session_pin`（仅 `_do_draw` 传 True），固定工作流
     优先级最高且会忽略对话/LLM 指定的名字；未固定时会话手动设置的值作为本会话默认，
     文生图再回退 v5.13.6 的内存记忆；
  ② `_remember_session_workflow` 同步把对话指定的文生图写入会话表（已固定则不覆盖）；
  ③ 会话限额与用户限额**并存**——`_check_draw_limit` 先查会话限额（不受全局
     draw_limit.enabled 影响，管理员仍豁免），`_record_draw_used` 无论用户限额是否
     可用都记会话用量与活跃时间；
  ④ 会话级 NSFW 覆盖全局群白名单，显式「禁止」时私聊也拦（出图 / 第三方平台 /
     放大 / 抠图 / 图库取图五处同口径）；信息卡片开关走会话覆盖；
  ⑤ 会话「禁用」在权限总闸之前拦截（管理端在线生图不受限）。
- WebUI 两条通道：内嵌 `webui_api.py` 新增 `/sessions` 系列 6 个接口；独立 WebUI
  `standalone_webui.py` 经既有 `_api_lora_translate` 适配器映射，保证同口径。
- 前端新增 `webui-src/src/views/SessionView.vue`（hash 路由 `/sessions`，PC 侧栏与移动
  导航同步加项）：四标签 + 统计卡 + 会话行卡片 + 配置弹窗；联系人同步从 aiocqhttp
  拉 get_friend_list / get_group_list 登记底表（未同步时也能显示图库里有出图记录的会话）。
- 「插件」标签数据来自图库/操作日志里 `user_id` 为 `plugin:<来源>` 的归档记录，
  只读展示最近工作流与统计，不提供固定/限额设置（插件侧本来就不建议限额）。

## v7.10.10（工作流下拉去掉「文生图 / 图生图」前缀）

在线生图页工作流下拉的每个选项前面原本带一个 `文生图` / `图生图` 类型徽章，
但页面顶部的模式切换（t2i / img2img）本就已经按类型过滤，同一列表里全是同一类，
前缀属于冗余。去掉 `WorkflowPicker.renderWfLabel` 里的徽章，只保留名称 / 底模 /
多参考 / 服务器信息；选中工作流下方的简介徽章保留（那是当前选中项的说明，不是列表前缀）。
纯前端展示调整，无行为变化。

## v7.10.9（修 UI：自动尺寸开关的标签与说明换行）

v7.10.8 新增的「自动尺寸」开关在窄栏里「自动尺 / 寸」被折成两行，右侧说明
「跟随所选 / 工作流默认」也跟着换行，观感差。纯样式修复（`ParamsPanel.vue`）：
`.ctrl-label` 宽度 44px → 52px 并加 `white-space: nowrap`（4 个 12px 汉字需约 48px，
原来放不下），`.auto-size-note` 加 `white-space: nowrap; flex: none`。
顺带让「尺寸来源」等同样 4 字标签也不再折行。无行为变化。

## v7.10.8（尺寸不再被提示词偷偷改：「自动尺寸」开关 + AI 想画面带画布尺寸）

现象（用户 2026-11-19 反馈）：参数区选「跟随工作流默认」，但出图尺寸会自动变化。

根因（不是没告诉 LLM 尺寸，而是提示词被当成了尺寸指令）：
- 工作台提交用的是 `_HeadlessEvent`，`message_str` 为空；`_ratio_source_text()`
  取不到用户原话就**回退到 positive 提示词**（`main.py:3343-3356`）。
- `ai_imagine` / ✨AI 生成 / 🪄润色产出的文本里极易出现 `portrait`、`landscape`、
  `square`、`高清`、`2K` 等内置比例/档位关键词；`_resolve_ratio_size()` 命中后
  `_decide_draw_size()` 里 `ratio_wh` 分支优先级**高于工作流默认**，尺寸就被改了。
- 跳过正则只认提示词里的「默认尺寸 / 工作流默认」字样，UI 选择根本不写进提示词，
  所以完全拦不住。

实现：
- **「自动尺寸」开关**（`ParamsPanel.vue` / `StudioView.vue` / `studio.ts`）：尺寸区
  新增 n-switch，tooltip 说明「开启后提示词里的比例/档位词自动决定尺寸；关闭时严格
  跟随所选尺寸或工作流默认」，选择用 localStorage 记住。默认**关闭**。
- **后端**（`main._do_draw` 新增 `size_from_prompt: bool = True`，工作台传 False）：
  关闭时 `_ratio_src` 直接置空 → `_resolve_ratio_size()` 返回 `(None, None)` → 尺寸
  只由 UI 参数或工作流默认决定。聊天侧等其它调用方不传该参数，旧行为不变。
  `studio_api.validate_params/_run` 解析并透传（工作台默认 False）。
- **AI 想画面带尺寸上下文**（`studio_api.ai_imagine`）：把当前工作流 `default_width×
  default_height` 写进 LLM prompt，要求按该画幅构思、且**不要**在提示词里写
  `1:1 / 9:16 / portrait / landscape / 高清 / 2K` 这类会触发尺寸改写的词
  （镜头/构图描述如 wide shot、特写不受限）。

注意：工作流自带放大链仍会让**最终成图**大于初始 latent（图库 `w/h` 为实测尺寸、
`in_w/in_h` 为输入尺寸），这与本次修的「比例词改尺寸」是两回事，属预期行为。

验证：`tests/test_imagine_translation.py` 扩到 17 项（新增画布尺寸告知与比例词禁令），
17/17 通过；`compileall`、`test_static_lint.py`（pyflakes，核对新参数链）、
`test_character_webui.py`（109/0）、`test_active_lora_merge.py`（800 组对拍）通过；
`build_webui.ps1` + `build_zip.ps1` 成功，产物 v7.10.8。

## v7.10.7（成果图「使用提示词」按钮 + 译文本地缓存，两处翻译不再重复耗额度）

需求（用户 2026-11-19 提出）：①「查看提示词」右边加「使用提示词」按钮，点击把该图
提示词覆盖填入输入框；②翻译文案存本地，不必每次重翻；LLM 生成的译文也要对应上。

实现：
- **使用提示词**（`ResultPanel.vue` / `StudioView.vue`）：操作条新增 **📝 使用提示词**
  按钮，取当前成果图 `params.positive` 经 `usePrompt` 事件覆盖写入 `p.positive`；
  输入框内容变化后，「想画面」的「看译文」按钮按原有比较逻辑自动失效，避免展示过期译文。
- **本地译文缓存**（新增 `api/promptTranslationCache.ts`）：走 storage.ts（内嵌页
  localStorage 不可用时自动降内存）。两处共用同一份缓存、同一套 key：
  - `ResultPanel` 点「查看译文」走 LLM 翻译成功后写入；打开弹窗/再点按钮先读缓存。
  - `PromptPanel`「🎲 想画面」得到的 `translation`（LLM 同次产出，`===ZH===` 分隔）
    按同一提示词文本写入。于是想画面看过的译文，在成果图再看直接命中，不再调接口。
  - key 用 djb2 hash + 文本长度二次校验（详细模式上千字提示词不适合直接当 key，
    同时防极端 hash 碰撞误用）；最多 200 条，超出按时间淘汰最旧。

验证：`compileall`、`test_static_lint.py`、`test_character_webui.py`（109/0），
以及 `test_imagine_translation.py`（15/0）、`test_active_lora_merge.py`（含 800 组对拍）
均通过；`build_webui.ps1` + `build_zip.ps1` 成功，产物 v7.10.7。

## v7.10.6（工作流自带 LoRA 可取消勾选：真排除出图 + 仅看已选筛选）

需求（用户 2026-11-19 提出）：工作流自带的 LoRA 也要能选中/取消选中；加筛选查看
已选 LoRA；自带的即使取消也要显示在列表里，只是不勾选。

为什么不能只改 UI：`_merge_active_loras()` 把 `loras_text` 里 `enabled=1` 的默认项
**无条件**并入 `active_map`，`apply_loras()` 据此注入节点、套预设、追加触发词。
仅在前端取消勾选 → 界面未选但实际仍加载，正是要避免的"UI 与实际不符"。
`weight=0` 也不算真禁用（节点仍在、触发词照样追加）。

实现：
- **前端**（`LoraPicker.vue` / `StudioView.vue` / `studio.ts`）：
  - 去掉自带 LoRA 的 `toggle()` 锁定与 🔒 圆点，取消后条目**仍留在列表里**、只是未勾选；
    「自带」角标保留，tooltip/底部提示改为「默认勾选、可取消；取消后本次出图不加载」。
  - 搜索框旁新增 **「仅看已选」** 切换按钮（不加弹窗，权重仍用行内滑块编辑）。
  - StudioView 维护 `disabledLoras`：`bound-change` 事件同步取消状态；切工作流不再把
    用户取消过的自带 LoRA 自动勾回；提交时只把「当前工作流自带且被取消」的名字
    写进 `StudioGenerateParams.disabled_loras`（复用历史任务参数时一并回填）。
- **后端**：
  - `studio_api.validate_params` 校验并归一化 `disabled_loras`（数组、去重、最多 32），
    `_run` 透传给 `_do_draw`。
  - `_do_draw` 新增 `disabled_loras` 参数；`_merge_active_loras` 末尾按名字（忽略大小写、
    精确相等）从 `active_map` 剔除，`loras_cfg` 保留该条目 → `apply_loras` 的
    `true_disable` 会真删已有节点/跳过注入。
  - 同步排除触发词链路：`_char_lora_triggers` 的候选里去掉这些名字，参数沿
    `_align_character_lora_triggers` / `_strip_lora_echo_appearance` / `_apply_multi_identity`
    → `_resolve_identity_anchors_v2` → `_resolve_identity_anchors` 逐层传递——否则节点
    已真删、提示词却还追加该角色触发词，再次造成不一致。其它调用方不传该参数，行为不变。

验证：`tests/test_active_lora_merge.py` 新增 disabled 排除用例（默认启用项/显式指定/
大小写/名字不同不误伤）全过，800 组随机对拍仍等价；`test_prompt_guard.py` 38 项全过；
`compileall`、`test_static_lint.py`（pyflakes，逐个核对参数链作用域）、
`test_character_webui.py`（109/0）通过；`build_webui.ps1` + `build_zip.ps1` 成功，
产物 v7.10.6。

## v7.10.5（AI 想画面「详细」开关：按需生成数百至上千字的丰富提示词）

需求（用户 2026-11-19 提出）：现在「🎲 想画面」生成的提示词太简陋，希望支持生成
几百甚至上千字，可加开关。

实现：
- **后端**（`studio_api.ai_imagine` 新增 `detail` 参数，`webui_api.studio_ai_imagine`
  透传）：
  - 默认（关闭）保持原口径：Danbooru 10~24 标签 / Qwen 1~3 句 / natural 2~4 句。
  - 开启后按底模格式展开：Danbooru 要求 **80~160 个标签、400~1200 字符**，按主体/
    外貌/服装/配饰/姿态/场景/光影/构图/画风九个维度逐层写；Qwen 6~12 句 300~800 字；
    natural 8~16 句 400~1000 字。仍禁止画质词（插件自动补）。
  - 英文提示词的同次译文要求同步展开到 200~600 字（仍是同一次 LLM 输出，
    `===ZH===` 分隔，不多调一次）。
  - 详细模式把 LLM 超时抬到至少 150s（前端 API 同步抬到 180s），避免长输出被截断。
- **前端**（`PromptPanel.vue` / `studio.ts`）：工具条「🎲 想画面」左侧加 **「详细」开关**，
  tooltip 说明「数百至上千字、更慢更耗 token、按需开启」；选择用 localStorage
  （`anima_imagine_detail`）记住。生成成功 toast 在详细模式下带实际字数。
  开关只影响「想画面」，不影响 ✨AI 生成/🪄润色。

注意：详细模式单次输出长很多，LLM 耗时与 token 消耗明显更高；默认关闭，
不开启时行为与 v7.10.4 完全一致。

验证：`tests/test_imagine_translation.py` 扩到 15 项（新增详细模式长标签串要求、
展开译文要求、默认模式仍简洁），15/15 通过；`compileall`、`test_static_lint.py`、
`test_character_webui.py`（109/0）通过；`build_webui.ps1` + `build_zip.ps1` 成功，
产物 v7.10.5。

## v7.10.4（想画面译文按钮找不到：移到输入框下方独立提示条 + 兜底翻译 + 中文误判修正）

现象（用户 2026-11-19 反馈）：升级 v7.10.3 后，点「🎲 想画面」没看到「看译文」按钮。

排查：按钮此前塞在提示词框下方工具条右侧（想画面/润色/开始生图之间），既不起眼，
且显示条件 `imaginedTranslation` 非空——以下两种情况都会让它静默消失：
- LLM 没输出 `===ZH===` 分隔符 → translation 为空；
- 英文标签里偶带中文角色名（如 `1girl, 初音未来, long hair`）被「含任一汉字即中文」
  的判定误杀，译文被清空。

修复：
- **前端**（`PromptPanel.vue`）：「看译文」从工具条移到**输入框正下方的独立提示条**
  （「🎲 刚生成的英文提示词，可看中文意思」+ 按钮），生成后一眼可见；toast 明确分
  三种情况——有译文提示点下方按钮 / 中文提示词说明无需译文 / 英文但无译文给 warning，
  不再让用户猜为什么没按钮。
- **后端**（`studio_api.ai_imagine`）：`===ZH===` 输出要求改成「必须严格遵守」格式；
  语言判定由「含任一汉字」改为**汉字占比 >30%** 才算中文（4/24 的角色名不再误杀）；
  英文提示词但 LLM 仍未给译文时**兜底调一次 `_translate_to_chinese_llm`**——正常遵守
  格式仍只调一次 LLM，不额外耗额度，仅在模型不听话时补救。
- **测试**（`tests/test_imagine_translation.py`）：从 9 项扩到 12 项，新增「夹中文角色名
  保留译文」「无分隔符兜底出译文」「中文不触发兜底」。

验证：12/12 通过；`compileall`、`test_static_lint.py`、`test_character_webui.py`（109/0）
通过；`build_webui.ps1` + `build_zip.ps1` 成功，产物 v7.10.4。

## v7.10.3（提示词译文改按需：查看提示词弹窗二次触发 + 中文不翻译；想画面一次 LLM 顺带出译文）

需求（用户 2026-11-19 反馈两点）：
1. 「看译文」按钮改成「查看提示词」：点开弹窗显示提示词，译文要在弹窗里再点
   「查看译文」才翻译——不点就不翻译，别白耗额度；**中文提示词不要翻译**（此前
   点开就把中文也送进翻译，纯属浪费）。
2. 真正想要的是「🎲 想画面」生成的英文提示词旁有译文按钮，点击查看中文译文；
   且最好在 LLM 生成提示词时顺带把译文产出，避免多调一次翻译接口。

实现：
- **ResultPanel.vue**：操作条按钮改为「查看提示词」；弹窗先只显示原文，英文提示词
  才出现「🇨🇳 查看译文」按钮，点击才走 `studioApi.translatePrompt`（命中前端缓存
  直接展示，不产生新请求）；`isChinesePrompt` 用 `/[\u4e00-\u9fff]/` 判定，中文时
  隐藏译文按钮、显示「提示词是中文，无需翻译」，`fetchTranslation` 内再做一次拦截。
- **想画面同次产出译文**（`studio_api.ai_imagine`）：prompt 要求英文提示词正文后
  用 `===ZH===` 分隔追加 1~2 句中文译文；解析时按分隔符拆 `text`/`translation`，
  LLM 不守格式就退回「只有提示词」不丢主产物，实际输出含汉字则清空译文。
  返回结构从纯字符串改为 `{"text", "translation"}`，`webui_api.studio_ai_imagine`
  兼容旧字符串返回值；`studio.ts.aiImagine` 类型同步。
- **PromptPanel.vue**：想画面结果旁仅当存在译文且输入框仍等于该次生成文本时显示
  「🇨🇳 看译文」（用户改过提示词按钮自动消失，避免展示过期译文），弹窗展示同次
  LLM 产出的原英文与译文，**查看不调用任何翻译接口**。

验证：新增 `tests/test_imagine_translation.py`（假 plugin 调真 `ai_imagine`）
9 项全过——英文分离/中文跳过/LLM 不守格式不丢正文/中文带分隔符仍清空/前缀清理；
`compileall`、`test_static_lint.py`、`test_character_webui.py`（109/0）通过；
`build_webui.ps1` + `build_zip.ps1` 成功。

## v7.10.2（图库超时：前端默认 15s→60s + stats 挪出事件循环，治「请求超时（15s 无响应）」）

现象（用户 2026-11-19 反馈）：图库页经常报「请求超时（15s 无响应）」。

根因（前端硬截断 + 后端偏慢叠加，不是服务端有 15s 限制）：
- `bridge.ts:270` 的 standaloneRequest 默认超时**写死 15000ms**（内嵌 `bridgeRequest`
  更短，仅 6000ms），到点 `AbortController.abort()` → 报上述文案。
- `GalleryView.vue` 的 13 个图库调用（search / stats / batch / backup / star / delete /
  restore / purge / scan_nsfw）**全部没传 `{ timeout }`**，吃到默认值。对照证据：
  `studio.ts:185` 的 `recentGens` 同样调 `gallery/search` 但显式传了 20000，所以
  「最近成品」一直正常、只有整页图库超时。
- 后端促因：`image_store.search()` 对每条结果调一次 `_gidx_rank()`（一次 COUNT 范围
  扫描），每页 20 张就是 20 次 COUNT；`gallery/stats` 约 10 条同步 SQLite COUNT
  （含 `image_tags` 的 `COUNT(DISTINCT …) JOIN`）直接在 async handler 里跑，
  **阻塞事件循环**，放大所有并发请求的等待。图库越大越容易逼近 15s。

修复（止血 + 去阻塞；N+1 批量化留待下一版单独做）：
- **前端**（`bridge.ts` / `GalleryView.vue`）：standalone 默认超时 15000 → **60000**，
  `fetchThumb` 默认同步放宽到 60000（独立模式走 `/img/{sha}/thumb` 直链本就不吃此超时，
  主要是内嵌页的 `gallery/thumb` 受益）；`GalleryView.vue` 增加 `gApiGet/gApiPost`
  两个本地封装统一传 `{ timeout: 60000 }`，13 个调用点全量替换——这样即使日后 bridge
  默认值再被改小，图库仍受保护，内嵌通道的 6s 默认也被覆盖。
- **后端**（`webui_api.gallery_stats` / `standalone_webui._api_gallery`）：`g.stats()` 改为
  `await asyncio.to_thread(g.stats)`，统计聚合不再卡事件循环；两条通道口径一致。

未做：`_gidx_rank` 逐条 COUNT 的 N+1 尚未改批量 SQL，大图库下 search 仍可能数秒——
这次只是把误截断的上限放开、并去掉事件循环阻塞，让慢请求能正常返回而不是被判超时。

验证：`compileall`、`test_static_lint.py`（pyflakes）、`test_character_webui.py`（109/0）
通过；`build_webui.ps1` + `build_zip.ps1` 成功，图库 13 个调用点与两处 stats 已核对。

## v7.10.1（在线生图页：🇨🇳 看译文——英文提示词一键翻译成中文，按需触发弹窗展示）

需求（用户 2026-11-19 提出）：在线生图页想看生成的英文提示词是什么意思。做成按钮点击
弹窗展示译文，触发式翻译（不随生图自动跑），只需要英文翻译成中文。

实现：
- **后端**（`main.py` 新增 `_translate_to_chinese_llm`，`webui_api.py` 新增
  `POST studio/translate_prompt`，双通道注册——`standalone_webui.py` 的
  `_api_studio` handler 表同步加映射，独立 WebUI 可用）：
  - 与现有 `_translate_llm`（中文描述→英文 Danbooru 标签）**方向相反**：把英文标签串
    忠实译成通顺中文画面描述，只输出中文、不新增原文没有的内容、画质前缀简要概括。
  - 复用 `translate_llm_model`（留空走 AstrBot 当前默认对话模型）与
    `llm_rewrite_timeout` 超时，token 以 `translate` 场景入账 token_store；
    无可用模型/超时/空结果均抛 `RuntimeError`，handler 转成明确错误文案。
  - 未复用 `translate_api`：该接口现有字段映射（`result_field` / `append_original`）
    语义固定为「中→英标签」，强行反向会拿到不符预期的产物；LLM 路径无需用户额外配置。
- **前端**（`api/studio.ts` 加 `studioApi.translatePrompt`，`ResultPanel.vue`）：
  - 画布操作条「📋 复制提示词」旁新增 **🇨🇳 看译文** 按钮，点击才发请求；数据取自当前
    会话条目的 `params.positive`（与复制提示词同一口径）。
  - `n-modal` 弹窗同时展示原英文与中文译文，含加载态与错误态；按提示词文本在前端
    `Map` 缓存译文，同一张图反复点不重复消耗 LLM。译文仅供参考，不影响实际出图。

验证：`compileall` 三文件通过；`build_webui.ps1` 构建通过；后端路由表双通道映射核对，
前端构建产物含新按钮与端点。

## v7.10.0（在线生图页：🎲 AI 想画面——按当前工作流底模格式自由创作提示词）

需求（用户 2026-11-19 提出）：加一个「直接用 AI 生成提示词」的功能——AI 自由发挥想一幅
画面（纯风景 / 一个女孩 / 多个角色 / 动漫角色 / 游戏角色等等），并根据当前所选工作流底模
推荐的提示词规则生成对应格式的提示词；可以根据用户输入的内容去生成，没有输入就自由发挥。

实现：
- **后端**（`studio_api.py` 新增 `ai_imagine` + 端点 `POST studio/ai_imagine`，双通道注册）：
  - 格式跟随底模 `prompt_style`（经 `_basemodel_of_workflow` 解析所选工作流的底模）：
    `danbooru` → 英文 Danbooru 标签（10~24 个，禁止画质词——插件自动补）；`natural` →
    自然语言 2~4 句（输出语言按底模 `priority_lang`：中文底模出中文、英文底模出英文）；
    `qwen` → 中文描述式（Qwen 口径）。
  - 输入框有内容 → 作为灵感围绕创作；**留空 → 自由发挥**，每次随机抽一个题材建议
    （纯风景/单人/多角色/动漫或游戏角色/动物/都市/和风/科幻/奇幻等 16 类）让重复点击
    画面不重样。
  - LLM 调用走 `context.llm_generate`（超时 `llm_rewrite_timeout`），token 以
    `studio_imagine` 场景入账 token_store，与聊天侧同款。
- **前端**（`PromptPanel.vue`）：提示词区右下角工具条新增 **🎲 想画面** 按钮
  （🎲 想画面 → 🪄 润色 → 🎨 开始生图 三个 AI 动作从左到右排成生图前的完整链路）；
  生成结果直接填入正向提示词框（可继续修改）；tooltip 说明灵感参考/自由发挥两种用法；
  AI 动作之间互斥 loading，防同时触发。

验证：`compileall` 三文件通过；`build_webui.ps1` 构建通过；桩 API 冒烟（CUA 真实点击）
确认：带灵感输入点击 → 请求携带 hint 且结果围绕灵感填入输入框；默认预填文本作为灵感
同样生效；🎲/🪄/🎨 三钮就位。

## v7.9.9（在线生图页：老版工作流参数读取对齐「读取文件中的采样器参数」+ 自带 LoRA 自动勾选展示）

需求（用户 2026-11-19 两点反馈）：①新版工作流参数读取没问题，老版本工作流没读成功——
参考老版工作流编辑弹窗的「读取文件中的采样器参数」就能获取到；②有的工作流本身就绑定了
LoRA，应该自动勾选并展示出来。

实现：
- **老版工作流参数读取**（`studio_api.py`）：新增 `_load_legacy_prompt`——内联
  `workflow_json` 优先，其次读 `workflow_dir/<workflow_name>.json` 文件（与
  `webui_api._read_workflow_sampler_file` 同一文件口径），带缓存；overview 对未绑定
  基础工作流的条目用它调 `workflow_builder.get_sampler_defaults` 现场提取
  steps/cfg/denoise/sampler/scheduler，前端照常渲染「工作流默认：N 步 · CFG x」。
  `_legacy_wf_roles`（图生图能力识别）同步改走统一加载器——文件口径的旧版条目
  类型识别此前也是漏的。
- **自带 LoRA 自动勾选**（`studio_api.py` + `LoraPicker.vue`）：overview 用
  `_loras_of` 解析每条工作流的 `loras_text` 下发 `bound_loras`（name+weight）；
  切换工作流时自动勾选进已选列表（权重=绑定值 > 库默认 > 0.8）。自带条目在
  选择器里**锁定不可取消勾选**（🔒 + 「自带」角标——出图时它们本就经 loras_text
  自动生效，取消勾选只会造成 UI 与实际不符）、权重仍可调（lora_map 覆盖），
  且不受底模兼容过滤约束（作者绑定为准）；hint 行显示「工作流自带 N 个」。

验证：后端单测（假 plugin 调真实 `overview()`）5 项全过——旧版文件工作流的
28 步/CFG 7/dpmpp_2m/karras 读取成功、bound_loras=[自带画风×0.7]、新版绑定但基础
工作流被删时 kind fail-open=img2img、兼容名单口径正确；桩冒烟确认自带 LoRA 自动勾选
（🔒+角标+权重 0.7+hint）与 Old1 的参数渲染（512×768 / 28 步 · CFG 7 · dpmpp_2m）。

## v7.9.8（在线生图页：模板库抽屉重做——修「卡片塞进页签」的结构性 bug + 加宽双列一目了然）

需求（用户 2026-11-19 反馈）：模板库样式有问题，抽屉加宽，要一目了然。

根因（真 bug，不是调样式）：`TemplateDrawer.vue` 用的是 `<n-tab>`（naive-ui 里它的
**默认插槽是页签 LABEL**），整个卡片网格被塞进了每个分类的页签标签里——页签文本
就是一坨卡片内容、面板宽度被标签撑爆、双列失效。正确组件是 `<n-tab-pane>`
（插槽=面板内容）。

改动（`TemplateDrawer.vue`）：
- `n-tab` → `n-tab-pane`（结构修复）；
- 抽屉宽度 420 → **640**（<720px 小屏仍占满）；
- 分类页签改为带计数（`画质 4 / 光影氛围 3 / 负向 1`）；
- 模板卡片改**双列网格**（auto-fill 260px），名称一行截断、内容 3 行截断
  （悬停 title 看全貌）、hover 描边高亮；
- 操作按钮紧凑化（追加/替换、加负向/设负向）；管理表单改双列表单
  （名称/分类同行、类型/启用同行）。

验证：`build_webui.ps1` 构建通过；桩 API 冒烟实测：页签文本为「画质 4 / 光影氛围 3 /
负向 1」而非卡片内容、抽屉 640px、双列布局成立（卡片等高同行、宽 291px）、8 张卡片
渲染正常。

## v7.9.7（在线生图页：🪄 润色改即用即点——点一下就地改写输入框，提交不再有隐藏二次加工）

需求（用户 2026-11-19 纠正）：v7.9.6 把润色做成了「控制提交行为」的开关，没搞懂——润色按钮
应该是**即用即点**的：用户输完提示词，想用 AI 润色就点一下，文本当场改写，而不是做成
决定提交路径的开关。

改动：
- **🪄 润色 = 动作按钮**（`PromptPanel.vue`）：点一下按当前上下文自动选润色方式——
  多参考编辑类工作流 → 编辑指令；动漫/danbooru 底模 → 中文翻译为标签、英文标签扩写；
  其余 → 中文改写为自然语言、英文标签扩写。结果**就地替换输入框文本**（用户可见可再改），
  toast 标明实际用了哪种方式。按钮 loading 态防重复点击。
- **`llm_refine` 概念整体移除**（`studio_api.py`）：提交永远 `raw_prompt=True`——
  用输入框最终文本出图，不存在隐藏的提交后二次 LLM 加工；validate/任务日志/参数回显
  同步清理（旧请求体里带 llm_refine 会被安全忽略）。
- 「✨ AI 生成」下拉保留：想手动指定润色方式时用它，🪄 是一键智能版。

验证：`compileall` 通过；`build_webui.ps1` 构建通过；桩 API 冒烟（CUA 真实点击）确认
中文输入点 🪄 → 自动走 translate → 文本就地改写（6 标签）、提交体 15 键且**无 llm_refine**。

## v7.9.6（在线生图页：「提交时润色」从配置项改为提示词区右下角的 🪄 主动开关）

需求（用户 2026-11-19 反馈）：「提交时让 LLM 再润色」不该是配置项——在线生图的提示词
都是用户确认了才会点开始生图，这种事应该由用户在提交那一刻主动决定。

改动（`ParamsPanel.vue` + `PromptPanel.vue` + `StudioView.vue`）：
- 左栏「生成参数」里的「提交时让插件 LLM 再润色」开关删除；
- 提示词区工具条右下角（🎨 开始生图左侧）新增 **🪄 润色** 图标切换钮：高亮=开（提交后
  插件按工作流风格自动翻译/改写，与聊天侧一致），灰色=关（直接用输入框原文出图），
  tooltip 按状态说明两种口径；
- **默认改为关**（原默认开）：与「用户主动决定」的口径一致；偏好存 localStorage
  （`anima_studio_llm_refine`）跨刷新保留；「复用参数」兜底同样默认关。

提交语义不变（`llm_refine=false` → `raw_prompt=true` 跳过插件 LLM 加工）。

验证：`build_webui.ps1` 构建通过；桩 API 冒烟确认左栏已无该开关、🪄 钮默认灰态、
点击后高亮且 tooltip 文案随状态切换、提交体 `llm_refine` 跟随开关与 localStorage 偏好。

## v7.9.5（在线生图页五连修：高级参数下拉化 + LoRA 全量可见 + 切工作流参数跟随 + 会话管理）

需求（用户 2026-11-19 五点反馈）：①高级区 sampler/schedule 改中文标题+下拉框（选项从
ComfyUI 官方枚举取）并加间距；②LoRA 切几种底模的工作流都是空的；③切工作流下方面板
参数从来不变化；④「本次会话」怎么新建从头来；⑤会话里不好看的图怎么从列表移除（仅页面级，
不动图库）。

修复与实现：
- **LoRA 全量可见（根因修复）**：overview 的兼容名单此前多了一刀 `enabled` 过滤——而
  聊天侧 `_lora_lookup` 按名字匹配**从不看 enabled**（库条目没开这个开关、默认 False ≠
  不可用），结果整库被滤空。去掉该过滤（`studio_api.py` + `LoraPicker.vue` 两处），
  与聊天侧口径完全对齐。
- **切工作流参数跟随**：根因是覆盖类参数（steps/cfg/denoise/sampler/调度器/宽高/尺寸来源）
  一旦手动调过就一直是显式值，切换工作流后面板仍显示旧值。现在切换工作流时自动把这些
  参数重置为「跟随工作流默认」——下方面板立即渲染出新工作流的实际参数
  （正向/负向提示词、种子、LLM 润色开关、LoRA 选择不重置）。
- **采样默认值兜底**：解析注记缺 `sampler_defaults` 时，用基础工作流原始 JSON 现场提取一次
  （`workflow_builder.get_sampler_defaults` 读节点当前值，最真实）。
- **高级区下拉化**（`ParamsPanel.vue`）：标题改中文「采样器 / 调度器」，输入框改 `n-select`
  （`filterable tag clearable`，枚举来自 ComfyUI `/object_info` 的 KSampler 类节点定义——
  新端点 `GET studio/samplers` 逐台提取 + 按服务器 key 模块级缓存，`comfyui_client` 新增
  `object_info()`；拿不到枚举时可手动输入）；两行下拉之间加 10px 间距，hint 显示枚举来源。
- **会话管理**（`ResultPanel.vue` + `StudioView.vue`）：成果条标题行加「🗑 新建会话」
  （二次确认——清空列表从头来，成品仍保留在图库）；成果条缩略图悬停出 ×，单张移除
  （仅从本条列表移除，不动图库；删当前图自动顺位切下一张）；空列表有引导文案。

验证：`compileall` 四文件通过；`build_webui.ps1` 构建通过；桩 API 冒烟（CUA 真实点击）
确认：enabled=False 的 LoRA 仍显示且兼容名单不再为空、高级区两枚中文下拉 + 10px 间距 +
枚举 6 项可选可写、切工作流后尺寸 832×1216→1024×1024 / 采样 24步·CFG4.5·euler_ancestral→
12步·CFG2·lcm 且手动选过的采样器被重置为留空、新建会话清空成果条、单张 × 移除。

## v7.9.4（在线生图页右栏三段化：任务 + 服务器队列概览 + 最近成品直连图库）

需求（用户 2026-11-19 反馈）：右栏只有任务列表，空间利用率不足，加点东西。

实现（右栏改为三段，任务弹性占满、其余按内容收紧）：
- **服务器状态**（新增组件 `ServerStatus.vue` + 端点 `GET studio/queue`，双通道同步注册）：
  逐台调 ComfyUI `GET /queue` 统计 running/pending，状态点绿=空闲 / 粉=忙（脉冲）/ 红=查询失败，
  忙时显示「运行 N · 排队 M」；单台失败不拖垮整体。轮询策略：有任务时随 1.6s tick 跟随刷新，
  空闲时约 5s 一次（每 3 个 tick）。
- **最近成品**（新增组件 `RecentGallery.vue`）：直连图库 `gallery/search`（`type=gen` 取最近
  9 张成品），3 列宫格；点缩略图切到中间画布、悬停出 🔍 大图 / 🖼️ 用作图生图（与中部
  成果条同套接力动作）；出图完成自动刷新，底部显示「图库里还有更多（共 N 张）」并直达图库页。
- `JobPanel` 任务列表改弹性填满（去掉 460px 死上限），右栏高度吃紧时任务列表内部滚动。

验证：`build_webui.ps1` 构建通过；桩 API 冒烟确认右栏三段渲染（服务器行「本地A卡 运行 1 ·
排队 2」「本地B卡 空闲」、最近成品宫格与「共 42 张」直达链接）、点缩略图切画布不开查看器、
用作图生图接力正常、页面无滚动条、零 JS 报错。

## v7.9.3（在线生图页大改版：三栏一屏 + 聊天式提示词区 + 工作流识别对齐 waifu 口径 + LoRA 兼容筛选 + 参数渲染工作流实际值）

需求（用户 2026-11-19 五点反馈）：①布局改左中右一屏展示完不要滚动条，正向提示词放中间底部、
开始生图按钮放输入框右下角（聊天窗口式），负向提示词放左栏最底；②加载进度面板太丑
（透明度/文案/转圈）；③文生图与图生图识别有问题（参考同工作区的「萌萌今日老婆」插件口径），
服务器要展示名字不要 ID；④LoRA 要按所选工作流筛选；⑤切换工作流后尺寸/步数等要渲染出
具体的工作流参数，而不是只会「留空跟随默认」。

修复与实现：
- **布局**（`StudioView.vue` + `PromptPanel.vue`）：三栏网格 `align-items: stretch` 各栏填满
  视口高度，页面级滚动条消失；正向提示词区移到中间画布下方（快捷标签行 + 输入框 +
  工具条，**开始生图按钮在输入框右下角**，与聊天窗口一致），负向提示词移到左栏最底。
  左栏超长时自身内部滚动（不出页面滚动条）；移动端退回纵向堆叠 + 内部滚动。
- **加载层重做**（`ResultPanel.vue`）：半透明背景改毛玻璃（`backdrop-filter: blur`），
  naive-ui spin 换成自旋环（accent 描边旋转圈）+「正在生成 / 排队中」分级标题 +
  「ComfyUI 正在绘制 · 已用时 Ns」副文案 + 不确定进度条动画。
- **工作流识别对齐 waifu 口径**（`studio_api.py`，参考 `astrbot_plugin_moe_waifu`
  `draw.workflow_img2img_capable` v0.3.6 三层判定）：手填 `image_node` 显式可用 →
  绑定基础工作流看解析注记的图节点（**查询失败按可用兜底，不再标「未知」**）→
  旧版未绑定看名字含「图生图」/ 现解析内联 JSON。此前只看 `roles.kind`，注记查不到
  就归错类。纯放大图仍标 upscale 不进下拉。
- **服务器展示名**：工作流绑定值按 `__template_key` → 名字 双段解析成 `comfyui_servers`
  里的**名字**展示（与 `_resolve_server` 同序）；解析不到不显示角标。此前直接把
  `server_key`（ID）当名字展示。
- **LoRA 按工作流筛选**：overview 为每条工作流预计算兼容名单（`_lora_matches_wf`
  底模族匹配，与聊天侧同规则），前端只列名单内的；切换工作流后已选 LoRA 里不兼容的
  自动移除并提示。
- **参数渲染工作流实际值**：overview 下发基础工作流解析注记的 `sampler_defaults`
  （steps/cfg/denoise/sampler）；采样滑条初始位置与提示行显示「工作流默认：24 步 ·
  CFG 4.5 · euler_ancestral」，尺寸输入框占位与「跟随工作流默认 832×1216」提示——
  不再是无从知晓的「留空跟随默认」。提交语义不变（未手动改仍传 null）。

验证：`compileall` 通过；`build_webui.ps1` 构建通过；桩 API 冒烟确认三栏一屏
（`scrollHeight == clientHeight`）、负向在左栏底部、开始生图在输入框右下、服务器名
「本地A卡」而非 ID、LoRA 只列兼容项、采样默认文案与滑条位置、提交链路与运行态
加载层（自旋环/进度条/分级文案）。真机待联调。

## v7.9.2（在线生图页布局修复：工作流改下拉选择 + 左栏可滚动）

需求（用户 2026-11-19 反馈）：「工作流选择做这么大干啥，可以做成下拉选择啊」「左侧面板咋没办法滚动呢」。

根因与修复：
- **工作流选择改下拉**：`WorkflowPicker.vue` 的卡片网格占屏太大，重写为 `n-select`
  （filterable 可搜）：选项用 `render-label` 渲染「类型徽章 + 名称 + 底模 + 多参考标 + 服务器」，
  选中项下方保留一行简介（类型/底模/服务器/多参考角标 + 描述，两行截断）。
  **已停用的工作流不再进下拉**（`compatibleWorkflows` 同步过滤——此前卡片可选中停用项，
  提交时才会失败），空列表时展示引导文案。
- **左栏滚不动**：外壳 `.app-shell/.app-content` 是 `100vh + overflow:hidden`，
  滚动必须由**页面内部**管理（ConfigView 用 `.cfg-scroll` 就是这个原因），
  而 `StudioView` 依赖了 body 滚动 → 内容被裁掉且无法滚动。
  补 `.studio-view { height:100%; flex column }` + 内部 `.studio-scroll { flex:1; overflow:auto }`，
  网格与提示词区整体放进滚动区。

验证：`build_webui.ps1` 构建通过；桩 API 冒烟确认 `.studio-scroll` 存在且可滚
（scrollHeight > clientHeight）、下拉渲染正常、停用工作流不出现在选项中。

## v7.9.1（在线生图页改版：多参考并入图生图，一个模式直接放多张参考图）

需求（用户 2026-11-19 反馈）：「多参考也属于图生图啊，可以选择多张参考图呢」——
v7.9.0 把页面拆成 文生图 / 图生图 / 多参考 三个页签，等于人为造出了「图生图只能放一张」
的限制；而多参考本就是图生图的超集。

根因与方案：后端 `_do_draw` 拿到多张参考图时**本来就会**自动探测工作流的 multi_image
节点（`TextEncodeQwenImage21`）决定注入方式，单图工作流取第一张——「多参考」从来不是
独立链路，只是 UI 把它拆出去了。改法：

- `studio_api.py`：模式归一为 t2i / img2img 两种（历史字面量 `multi_ref` 仍接受并归一化，
  兼容旧会话存档）；`validate_params` 去掉「多参考至少 2 张」校验，图生图只需 ≥1 张；
  任务协程去掉 img2img 的 `[:1]` 截断，1..N 张全量交给 `_do_draw`（数量上限仍由
  `_img2img_max_refs` 按工作流条目裁剪）。
- `StudioView.vue`：页签合并为 文生图 / 图生图 两个；图生图参考图上限 = 工作流条目
  `max_refs`（缺省全局值），提示语改为「可放多张：支持多参考的工作流按图1/图2 逐张注入，
  单图工作流取第一张」；`onModeChange` 对旧存档的 multi_ref 归一化。
- `PromptPanel.vue`：占位提示与 AI 菜单的「图像编辑指令」项改由 `refCount`（已传参考图数）
  + 工作流 `multi_image` 能力驱动——单张参考图 + 普通图生图工作流时不再出现编辑指令项。

验证：`compileall` 通过；`build_webui.ps1` 构建通过；桩 API 冒烟确认两页签 / 图生图
参考图区（0/N）/ 合并提示语 / AI 菜单条件项 / 无参考图时开始按钮禁用且不发请求。

## v7.9.0（在线生图工作台：WebUI 里直接选工作流 / LoRA 出图，不用切到聊天窗口）

需求（用户 2026-11-19 提出）：控制台加一个「在线生图」页——UI 做好一点、页面丰富一点、功能多多；
提示词能通过 LLM 生成，还要有预设提示词模板；支持文生图 / 图生图 / 多参考图生图；
工作流和 LoRA 都可以选择。设计口径全文见仓库内 `docs/TODO-在线生图.md`。

方案（核心原则：**生图执行不另起炉灶**）：WebUI 层只做「参数收集 + 任务管理 + 结果展示」，
出图全流程复用 `_do_draw(external=True)`——它是本插件唯一的出图写入口，权限、LLM 润色分发、
LoRA/预设注入、尺寸开关、参考图上传、NSFW、图库归档、出图记录与聊天侧完全一致。
新增顶层模块 `studio_api.py`（模板库 SQLite + 内存任务管理器 + LLM 生成调度），
`main.py` 挂 `self.studio` 实例并加进热重载列表；两条 WebUI 通道共用同一实现
（`webui_api.py` 注册 14 个 `studio/*` 路由 + `standalone_webui.py` 以
`_api_lora_translate` 同款 adapter 复用），`ROUTE_METHODS` 方法表随之自动同步。

功能要点：
- **三模式**：文生图（t2i）/ 图生图（img2img 单参考）/ 多参考（multi-ref，最多 `max_refs` 张，
  提示词可用「图1」「图2」指代参考图）；工作流选择器按基础工作流解析出的 `kind` 自动分组过滤，
  切模式自动换适配的工作流，多参考能力（`TextEncodeQwenImage21`）以角标标注。
- **LoRA 可选**：列表带搜索 / 分类 / 底模 / 触发词展示，选中后可调权重（0~1.5 滑条）并选用
  LoRA 预设；触发词随出图自动追加（与聊天侧同口径）。
- **LLM 提示词生成**：正向提示词旁「✨ AI 生成」下拉提供 扩写细节 / 中文→Danbooru 标签 /
  动漫改写 / 自然语言改写（多参考模式追加「图像编辑指令」），复用聊天侧同款
  `_enhance_prompt_llm` / `_translate_llm` / `_rewrite_to_*` 方法，token 照常入账 token_store。
- **预设提示词模板**：`studio.db` 模板库，内置 6 大类 30+ 条（画质 / 视角构图 / 光影氛围 /
  服装配饰 / 表情动作 / 风格画面 + 负向），抽屉按分类页签浏览，一键「追加 / 替换」正向或负向，
  支持自建模板的增删改与「补齐内置」；正向编辑器上方另有快捷标签行。
- **生成参数**：比例 × 档位尺寸选择（复用 `size_tiers` 对照表）+ 自定义宽高；steps / CFG /
  降噪（图生图）滑条；种子留空随机；高级区可覆盖 sampler / 噪声调度；「提交时让插件 LLM
  再润色」开关（关 = `raw_prompt=True`，只用页面里已润色的原文）。
- **任务管理**：提交即建后台任务（并发上限 4），1.6s 轮询状态；画布区实时显示排队 / 生成中
  与耗时，完成后自动进「本次会话成果条」（localStorage 持久化 15 条，刷新不丢）；任务历史
  支持看图 / 复用参数 / 放弃等待，「中断当前」按钮带二次确认（ComfyUI `/interrupt` 是全局操作，
  `comfyui_client` 新增 `interrupt()`）。
- **结果接力**：成品支持 大图（复用 `ImageViewer`）/ 下载 / 换种子重跑 / 用作图生图（图库图
  一键转参考图，跨模式接力）/ 复制提示词；所有成品经 `_do_draw` 自动归档进图库，
  归属记 `plugin:webui_studio`，图库页 / 出图记录无需改动即可看到。
- **权限与配额口径**：控制台生图不判聊天白/黑名单、不占聊天配额（`_do_draw` 准入段按
  `source == SOURCE_WEBUI_STUDIO` 放行，独立通道本就有访问口令保护；配额对「未识别到用户」
  本就跳过）；PC 三栏布局 + 移动端单列堆叠，深浅色走既有 CSS 变量。

边界说明：任务历史仅内存（重启清空，成品图在图库不丢）；第三方平台（NAI 等）不在本页范围；
参考图上传上限 12MB/张（复用独立通道 24MB base64 余量），临时参考图 2 小时后清理。

验证：`compileall` 五个后端文件零语法错；`build_webui.ps1` 构建通过（单 bundle 2.17MB）；
桩 API 冒烟（真实前端产物 + 假 `/api/*`）实测通过——页面骨架 / 工作流默认值预填 / 提交→
运行态→完成态渲染 / 成果条 / 模板追加 / AI 生成 / 多参考联动换工作流 / LoRA 权重与预设 /
换种子重跑 / 用作图生图 / 中断确认弹窗，全程零 JS 报错。真机联调（真实 ComfyUI 出图）
待用户环境验证。

## v7.8.21（修复出图成功后图迟迟不发：图库归档同步 SQLite 卡死事件循环 30+ 秒）

现象（用户 2026-11-18 实报）：ComfyUI 后台约 20 秒就把图画好了，但群里要等 1 分多钟图才发出来；期间 bot 整个卡住、gscore_adapter 与 onebot 断连重连。主日志有 `Event loop lag detected: 52.622s`。

根因（watchdog 线程栈铁证 `data/logs/event_loop_watchdog.log`）：6 次事件循环停摆 30~33 秒，其中 4 次主线程栈顶一致：
`_do_draw → gallery.archive_image → ensure_user → conn.execute`（`image_store.py:1647`），
另一次是 WebUI `gallery_search → count_search → conn.execute`。
两个成因：
- ① 图库归档/检索的 SQLite 操作是同步的，直接在事件循环主线程执行——一次锁等待/查询慢就把整个 bot 事件循环卡住，发图协程、onebot 心跳全部停摆（心跳超时即掉线）。
- ② 后台 NSFW 全库扫描线程 `_scan_nsfw_worker` 旧实现是「推理一张→写一条 UPDATE→每 10 张 commit」，ONNX 推理每张数秒且全程持有写事务，主线程归档的 `ensure_user/commit` 抢锁被卡 30+ 秒，这是触发①的写锁源头。

修复（三层）：
- 治本：`image_store` 新增 `async_call`/`aarchive_image`/`asearch`/`acount_search`，把同步 SQLite 调用丢 `asyncio.to_thread`，事件循环不再被 DB 阻塞。连接改为 thread-local（`threading.local` + `check_same_thread=False`），工作线程各用各的连接，`close()` 统一关闭；加 `busy_timeout=8000` 给锁等待设上限。
- 调用点：`main.py` 7 处归档（NAI/ComfyUI 主链、放大、抠图、参考图）、`/图库` 列表/收藏/搜索检索，双 WebUI 通道（`webui_api.py`、`standalone_webui.py`）的 `gallery_search` 与平台测试归档全部改走 async 包装。
- 锁竞争：NSFW 后台扫描改为「先纯推理收集结果，再集中短事务 `executemany` 写回并立即 commit」，慢推理不再持有写锁。
- 附带：`oplog_store` 连接同样改 thread-local，避免归档线程池里的 `on_dedup` 回调跨线程写报错。

验证：`compileall` 五文件零语法错；pyflakes 无 undefined name；图库异步归档/检索线程池实测通过；gallery_lists / image_store_today / search_filters / module_lists / gallery_batch / gallery_filters_refs / merge_ai_reply / at_and_suppress / wait_for_result 全部通过。

## v7.8.20（紧急修复：v7.8.18 拆函数把 base_timeout 抽走导致所有绘图崩溃）

问题（用户 2026-11-18 实报）：星语等所有跨插件调用绘图全部失败，
萌绘日志：`[llm_draw] 工具执行异常 … NameError: name 'base_timeout' is not defined`。

根因：v7.8.18 把等待超时计算抽成 `_decide_wait_timeout` 时，`base_timeout` 变成
纯函数内部局部变量，但 `_do_draw` 调用点后面那条【队列】日志仍在引用它。
**测试盲区**：三刀的对拍测试都只验证抽出的纯函数本身，没有验证调用点上下文
是否还引用被移走的内部变量；而 `test_static_lint.py`（pyflakes 抓 undefined name）
本该拦住——但我在 v7.8.18/v7.8.19 发布前**没跑它**。

修复：
- `_do_draw` 调用点恢复 `base_timeout` 局部变量（传给纯函数并供日志使用）。
- 顺带修 pyflakes 同批抓出的既有 bug：`_draw_continue`（续画分支）里
  `external=_ext` 的 `_ext` 在本作用域未定义，改为 `_is_external_call(source)`。
  该 bug 只在「一次要求 N 张、超单批上限转后台续画」且外部插件调用时触发。

验证：`pyflakes main.py` 零 undefined name；三刀 800 组对拍全过；
跨插件契约 13 项全过。

**发布纪律（重要）**：拆函数/改结构后，发布前**必须**跑
`uv run --no-project --python 3.12 --with pyflakes python -m pyflakes main.py`，
不能只跑对拍测试——对拍覆盖不到调用点的悬空引用。

## v7.8.19（拆函数第三刀：LoRA 启用合并抽成纯函数；测试基线全绿）

改动：
- 从 `_do_draw` 抽出 27 行「本次启用 LoRA 合并」为模块级纯函数
  `_merge_active_loras`（无 self / 无 await / 无 IO）；用户原话命中仍由调用方
  调 `self._match_loras_by_raw_message` 后作为参数传入。
  优先级：工作流默认 → 原话命中 → 显式指定；原话点名同系列
  （「娜娜莉」vs「娜娜莉2」）时忽略 LLM 指定的那个。
- 新增 `tests/test_active_lora_merge.py`：固定场景覆盖优先级/同系列冲突/空值，
  再对 800 组随机参数逐字对拍，全等。

顺带清理（测试基础设施，与产品逻辑无关）：
- v7.8.4 引入 `_HeadlessEvent` 后，11 个 AST 测试用「第一个 ClassDef」定位
  插件类，拿到的是空壳类——本轮全部改为按类名 `ComfyUIDrawPlugin` 精确定位；
  全局搜索确认已无同类写法。
- `test_prompt_boost.py` 的 `_enhance_prompt_llm` 桩补 `lora_ref`（同类签名滞后）。

验证：三刀各自 800 组对拍全过；此前受影响的 11 个 AST 测试 + 扩写/回退/
语种契约/底模筛选/强制出图/抠图/多参考图/会话隔离等测试族全部通过。

## v7.8.18（拆函数第二刀：等待超时决策抽成纯函数）

改动：
- 从 `_do_draw` 抽出等待超时计算（原 9616-9640）为模块级纯函数
  `_decide_wait_timeout`（无 self / 无 await / 无 IO）：`squeeze_fn` 传
  `_wait_timeout_with_budget` 真静态方法，配置项由调用方读好后传入；
  `hard_cap` 一并返回供日志使用，避免重复读配置。
- 新增 `tests/test_wait_timeout_decision.py`：AST 抠出真实新函数与真 squeeze
  方法，800 组固定种子随机参数对拍全部返回值（含预算收紧标志与轮询间隔）。
- 顺带修复 `tests/test_wait_for_result.py` 的同类 ClassDef 定位问题
  （v7.8.4 引入 `_HeadlessEvent` 后拿到空壳类，第 6 项 StopIteration）。

验证：800 组对拍、`test_wait_for_result` 6 项、第一刀对拍、
`test_third_party_flags` 全过。产品行为未变。

## v7.8.17（测试基线修复：桩签名滞后导致的 9 项既有失败）

背景：v7.8.16 修好三个 AST 测试的 ClassDef 定位后，暴露出 9 项既有失败——
经逐项核查，**全部是测试桩滞后于产品演进，产品代码零问题**：

- v7.8.4 新增 `_HeadlessEvent` 后，多个测试用「第一个 ClassDef」定位插件类，
  拿到的是空壳类（v7.8.16 已修三个，本轮补齐 `test_refine_fallback.py` 两处）；
- v7.5.x 起各 `_rewrite_*` / `_enhance_prompt_llm` 统一新增 `lora_ref` 参数，
  测试桩停在旧签名 → `TypeError` 被产品代码的宽 `except` 吞掉 → 静默返回原文，
  表现为「Qwen 规范没走」「提示词没扩写」等假失败；
- `_resolve_prompt_plan` 会调 `self._is_moss_image(wf)`，桩缺该方法同样被吞异常，
  导致所有场景退化成 `legacy` 分支。

修复（只改测试桩，不动断言、不动 `main.py`）：
- `test_prompt_lang_contract.py`：补 `_is_moss_image` 与 5 个 `lora_ref` 形参；
- `test_third_party_flags.py`：补 `_enhance_prompt_llm(..., lora_ref="")`；
- `test_refine_fallback.py`：两处 ClassDef 定位改按类名，补 `_is_moss_image`
  与 4 个 `lora_ref` 形参。

验证：三个文件 + `test_size_helpers` / `test_draw_size_decision` 全部通过，
测试基线恢复全绿。产品行为未变。

## v7.8.16（拆函数第一刀：尺寸决策抽成纯函数）

背景：`_do_draw` 约 2142 行、`llm_draw` 约 1345 行，是「改一处容易炸全链路」的根源。
按「先抽纯计算、后抽带 IO 的编排」推进，本轮只做风险最低的第一刀。

改动：
- 从 `_do_draw` 抽出 79 行四层尺寸决策为模块级纯函数 `_decide_draw_size`：
  无 self / 无 await / 无 IO；两处 `self._cfg` 全局上限由调用方读好后传参。
  档位 → `lock_size` → 档位上限 → max_w/h → 全局硬上限的顺序与所有 `_wh_src`
  文案逐字保留。
- 新增 `tests/test_draw_size_decision.py`：AST 抠出真实新函数，与抽取前逻辑对拍，
  800 组固定种子随机参数比对 `(w, h, _wh_src)` 全等。

顺带修复（既有问题，与本次拆分无关）：
- v7.8.4 引入 `_HeadlessEvent` 后，三个 AST 测试用「第一个 ClassDef」定位插件类，
  实际拿到的是 `_HeadlessEvent`，长期 KeyError 崩溃。改为按类名
  `ComfyUIDrawPlugin` 精确定位：`test_size_helpers.py`、`test_prompt_lang_contract.py`、
  `test_third_party_flags.py`。
- 修好定位后暴露 2 组既有失败（不在本轮范围）：语种改写 8 项、提示词增强 1 项，
  均为测试期望与当前实现不匹配，此前被 KeyError 掩盖。

验证：800 组对拍、`test_workflow_v7` 25 组、`test_size_helpers`、`test_external_actor`
7 项、`test_module_lists`、`test_orig_size_guard` 全过。

## v7.8.15（并发审计结论 + 五个零覆盖模块补测）

调查：此前代码审查列出的 7 处「共享状态无锁」（`_last_events`、`_server_pending`、
`_force_draw_marks`、`_draw_run_state`、`_unl_users_set`、`_share_tokens_mem` 等），
经逐点核查**全部不需要加锁**：
- 两条 WebUI 通道都跑在 AstrBot 主 event loop（`standalone_webui` 用 `AppRunner`
  与 AstrBot 共用事件循环，未新建线程）；
- 这些状态的读写方法都是同步 `def`、内部零 `await`，GIL 下不会被其他协程穿插；
- 约 40 处 `asyncio.to_thread` 全是文件 I/O / NSFW 推理，没有一处碰上述状态。
强行加 `asyncio.Lock` 反而要把同步方法改成 async、制造新 await 点与死锁面。

需要守住的两条变更红线：`_local_queue_ahead` → `_local_queue_add` 之间不要插入
`await`；`_share_tokens_mem` 相关方法不要改成 async 或搬进线程池。

补测：新增 `tests/test_uncovered_modules.py`，覆盖此前只有清单守卫、零行为断言的
5 个模块：`platform_store` 六个纯函数、`quota_store` 时间对齐与计数、
`token_store` 桶键与写入、`oplog_store` 写入/查询与 extra 解析、
`nsfw_detector` 阈值钳制与假分类器判定。纯标准库 + 临时目录，不依赖网络与真实模型。

## v7.8.14（独立 WebUI 回收站：彻底去掉无人读取的 thumb 生成）

问题：v7.8.13 把两条通道回收站列表的「原图内联编码」改成「300px 缩略图内联编码」，
止血但没根治。核对前端后发现新版 `GalleryView.vue` 的缩略图来自 `fetchThumb()`
（`bridge.ts:382`）：独立模式直接返回 `/img/{sha}/thumb` 直链，`thumbCache`
完全不读接口返回的 `thumb` 字段——后端每页生成 200 张缩略图仍是纯浪费。

根因：两条 WebUI 通道的响应结构被强行保持一致，但前端取图方式本就不同——
独立页用直链（`<img>` 可直接加载），内嵌页因 AstrBot 登录鉴权（直链会 401）
才需要内联 data URL。

修复：
- 独立通道 `StandaloneWebUI` 的 `/gallery/trash` 直接返回 `search` 结果，
  不再生成任何 `thumb`；内嵌通道 `WebUIApi.gallery_trash` 保留 300px 缓存缩略图。
- `tests/test_orig_size_guard.py` 守卫升级：独立通道禁止出现 `read_bytes` /
  内联编码 / `_thumb_cached` / `r["thumb"]`，内嵌通道仍须用缓存缩略图。
- 回归 `test_character_webui.py` 109/109 通过。

## v7.8.13（大图传输收紧：回收站改缩略图，原图 base64 加 8MB 上限）

问题：三处内联 base64 路径缺少体积约束：
- `gallery_image?raw=1`（内嵌页下载原图）此前**没有任何上限**，直接读整张
  归档图转 base64 塞进 JSON；
- `_orig_data_url_sync` 默认上限 24MB，base64 放大约 1.33x → 约 32MB 字符串，
  并发几路即可打满内存/带宽；
- 两条通道的 `/gallery/trash` 把最多 200 张**原图**逐张转 base64 当缩略图
  （3MB/张 → 600MB 读盘 + 800MB JSON），是本次最大的风险点。

说明：独立 WebUI 的大图走 `/img/{sha}` 二进制直链，不经 base64；内嵌页因
AstrBot 登录鉴权下 `<img>` 直链会 401，才需要内联 data URL。

修复：
- 新增 `_ORIG_B64_MAX = 8MB`；`_orig_data_url_sync` 默认改用该值，超限仍返回
  None（调用方回退缩略图）。
- `gallery_image?raw=1` 超限返回 413，提示改用独立 WebUI 下载原图。
- 内嵌 `WebUIApi.gallery_trash` 与独立 `StandaloneWebUI` 的 trash 分支均改用
  带 LRU 缓存的 300px 缩略图（`_thumb_cached`）；前端 `thumb` 字段仍是 data URL，
  无需改动。
- 新增 `tests/test_orig_size_guard.py`：AST 抠纯函数真测 8MB 边界，静态守卫
  两条通道回收站不再读原图、raw 分支有上限。

## v7.8.12（HTTP 会话统一：共享池 + 卸载关闭，修掉热重载泄漏）

问题：会话策略散在三个模块且各有缺陷：
- `nai_client.py` 的进程级 `_SHARED_SESSION` 复用连接，但全文没有 close 路径——
  每次热重载都会泄漏一个连接池（内部模块 reload 重建模块级变量）；
- `danbooru_client.py` / `translate_client.py` 每次请求新建 ClientSession，
  而这两个客户端在 `main.py` 里每次调用都新建实例（无缓存），连接毫无复用；
- `webui_api.py` 等处的每请求会话是低频操作且 `async with` 自动关闭，无泄漏，不动。

根因：缺少统一的会话生命周期管理，且「共享」与「配置隔离」没分开——
headers / timeout / proxy 随用户与端点变化，塞进 session 构造会串味
（典型事故：上一个请求的 Bearer token 被带到下一个不同用户的请求上）。

修复：
- 新增 `http_session.py`：按 `trust_env` 分桶的共享池（走代理的 NAI 用 True、
  本地 Danbooru / 翻译服务用 False）；headers / timeout / proxy 一律走请求级参数；
  池挂在 `aiohttp` 模块对象上，跨 `importlib.reload` 保留同一批连接，
  既复用连接也不泄漏旧池；带 event loop 感知，loop 变了就换会话。
- 三个客户端接入共享池；`main.py` 热重载列表加 `http_session`（首位），
  `terminate()` 调 `close_all()` 统一关闭；`build_zip.ps1` includeList 同步。

实测踩坑（保留结论，别再踩）：
- 跨 loop 的旧会话不能直接同步调 `TCPConnector.close()`——aiohttp 3.x 里它是
  coroutine，会产生 "was never awaited" RuntimeWarning；改用
  `loop.create_task(session.close())` + done callback 消费异常。
- 跨 `asyncio.run` 复用会话会抛 `Event loop is closed`（`test_logic.py` 实测命中），
  所以池必须记 loop。
- `test_logic.py` 末尾补 `close_all()`，否则独立脚本退出时报未关闭会话。
- 新增 `tests/test_http_session.py`：分桶复用 / reload 存活 / 跨 loop 换会话 /
  统一关闭 / 三客户端接入 / 三处清单齐全，全通过。

## v7.8.11（图库列表：删掉逐行冗余计数，索引方案实测回退已撤销）

问题：`gallery_list` / `favorites_list` 的 SELECT 各带两个相关子查询算 `lc`/`fc`，
但这两个值既不参与排序（前者按 `created_at`、后者按 `f.created_at`），
`_row_to_dict` 也不读——紧随其后的 `_share_enrich` 已用 `IN (...) GROUP BY`
批量算过 `like_count` / `favorite_count`。3000 张图下等于每次列表请求
白跑约 6000 次索引查找。

根因：早期从 `world_list` 复制时没做区分——`world_list` 的热度排序
`ORDER BY (lc+fc) DESC` 确实需要 `lc`/`fc`，另两个列表不需要。

探索中被否决的方案（保留结论，避免以后重试）：
- 给 `images` 加 `(deleted,status,created_at,sha256)`、
  `(user_id,deleted,status,created_at)` 和 `image_favorites(user_id,created_at)`
  复合索引：EXPLAIN 显示 TEMP B-TREE 消失，但 3000 张图 A/B（预热+交替+中位数）
  实测 `search` 慢 4.4~4.7x、`favorites_list` 慢 8.7x——更宽的索引让 SQLite
  放弃原本更优的 `idx_images_created` / `idx_images_user`。
- `world_list` 热度排序改聚合后 LEFT JOIN：省掉逐行子查询，但派生表每次全扫
  点赞/收藏表，实测慢 16%；原相关子查询有 `sha256` 索引、每行只需两次查找。

修复：
- `gallery_list` / `favorites_list` 删掉 `lc`/`fc` 子查询，计数仍由 `_share_enrich`
  填充，前端字段不变。A/B 实测 `gallery_list` 快约 22%，其余场景持平。
- 新增 `tests/test_gallery_lists.py`：真库校验热度排序、计数填充、`owner_is_me`，
  并静态守卫两个列表不得再加回逐行计数子查询。
- 在索引创建处留下实测结论注释，防止看到 TEMP B-TREE 就盲加索引。

## v7.8.10（检索条件收敛：计数与列表共用一个 WHERE builder）

问题：`count_search` 与 `search` 的十余个过滤条件逐行复制，只共用了 `type_filter_sql`。
v6.0.0 曾只给其中一处补 `is_global=1`，导致「`/图库 取图 <编号>`」按编号取回的图
与列表里显示的不是同一张。两处注释都记着这次事故——说明先前只修了那一处，
没有消除「同一规则写两遍」的根因，下次新增过滤条件仍会漂移。

根因：可见性、会话范围、关键词、标签、类型、收藏、用户、NSFW、平台等条件
在两处各写一遍，任何一侧漏改都会让计数与列表（以及 `_gidx_rank` 编号定位）失配。

修复：
- `image_store.py` 新增 `build_search_where()`，一次性生成全部 WHERE 片段与参数；
  `count_search` / `search` 均改为调用它，条件只保留一份。
- 新增 `tests/test_search_filters.py`：把重构前的条件拼装原样留作参考实现，
  逐字对拍生成的 SQL 与参数顺序；再用真 SQLite 造覆盖各维度的数据，
  17 组条件断言 `count_search` 与 `search` 命中数一致。
- `tests/test_gallery_filters_refs.py` 的静态断言跟着上移一层：
  校验两处都调用 `build_search_where`，且 builder 内部仍复用 `type_filter_sql`。

## v7.8.9（热重载清单补齐：workflow_parser 不再跑旧解析规则）

问题：`workflow_parser.py` 在打包清单 `build_zip.ps1` 里，却不在 `main.py` 的
`importlib.reload` 依赖列表中。从旧版本热更新上来的实例，`sys.modules` 里始终是
首次加载的旧解析器——即使改了节点定位规则（正/负向写入点、LoRA/CLIP 锚点、图输入等），
`workflow_store.py` 仍按库里的旧 `roles` 注记定点改写工作流，出图错位且没有任何日志提示。
这与 v7.7.67 的 `prompt_guard.py` 漏重载是同一类事故。

根因：重载列表是手写元组，新增顶层模块时只记得同步打包清单、漏了重载列表；
且 `importlib.reload` 不级联依赖，reload `workflow_store` 不会连带重载它 import 的
`workflow_parser`。仅靠注释里的历史教训防不住下一次。

修复：
- `main.py` 依赖重载列表补上 `workflow_parser`，按依赖顺序排在 `workflow_store` 之前。
- 新增 `tests/test_module_lists.py`：从磁盘真实顶层 `.py` 反推，校验
  「重载列表 / 打包清单 / 磁盘文件」三方一致，并反向检查清单里已不存在的模块残留。
  实测模拟漏掉 `workflow_parser` 时守卫会报错，不是空跑。

## v7.8.8（图库批量操作：批量删除/恢复/彻底删除）

需求：WebUI 图库加批量选择，能一次删多张；回收站也支持批量恢复与彻底删除。

实现：
- `image_store.py` 新增 `batch_op(action, shas)`：逐张复用现有 `delete`/`restore`/
  `purge`，收集 `{ok, failed, total, failed_shas}`，单张异常不中断整批、sha 去重。
  收藏图按既有规则拒绝删除，计入 failed_shas 供前端提示。
- 新路由 `gallery/batch`（POST，body `{action, shas}`）：内嵌通道 `webui_api.py` 与
  独立通道 `standalone_webui.py`（用户主力）两条都加，避免独立 WebUI 404。
- `GalleryView.vue`：工具栏加「批量操作」开关；开启后卡片点选（勾选框+高亮），
  批量条提供「全选本页/清空/退出」+ 按视图区分的操作（普通=批量删除移回收站；
  回收站=批量恢复/批量彻底删除，均二次确认）。翻页/搜索/切 tab 自动清空已选，
  避免跨页误删；结果按 ok/failed 分别提示。
- 自检 `tests/test_gallery_batch.py`（真 SQLite）：10 项全过，覆盖删除（含收藏图
  拒绝）、恢复、彻底删除、去重、空 shas、未知 action。批量操作的手动二次确认
  由前端 n-popconfirm 承担，UI 已验证随构建通过。

## v7.8.7（图库筛选与多参考图三处修复）

问题（WebUI 图库）：
1. 筛选「图生图」后分页器消失；
2. 筛选「参考图」列表为空；
3. 一次出图传多张参考图，大图查看器只显示第一张。

根因：
- `search()` 对 img2img 用 `is_img2img=1`，但 `count_search()` 直接按
  `source='img2img'` 过滤——图生图成品图 `source` 其实是 `gen`，计数恒为 0，
  前端 `total=0` 就把分页器隐藏了。
- 参考图归档时写的是 `source='user'`（`SRC_REF` 导入后从未使用），而筛选按
  `source='ref'` 查，必然为空；统计里的「参考图」也恒为 0。
- `ref_sha256` 是单值列，主链路只把第一张参考图的 sha 写进去，查看器也只加载
  一个 refSha，一对多被压成单值。

改动：
- `image_store.py` 新增 `type_filter_sql()` 供 `search` / `count_search` 共用，
  根治两处口径漂移：img2img 按 `is_img2img=1`、ref 同时命中 `source IN ('ref','user')`。
  分页器与「N 条」统计恢复，「参考图」能看到已归档的图。
- 参考图 sha 支持多张：`main.py` 归档时逐张收集、逗号拼接、去重写入 `ref_sha256`
  （单张仍是裸 sha，旧数据与所有下游调用天然兼容）。
- `ImageViewer.vue`：新增多参考图模式（`ref_sha256` 逗号串拆数组、并行加载、
  横向缩略并排、点击任一张可换到主图位），单参考图路径完全不变。
- 自检 `tests/test_gallery_filters_refs.py` 10 项全过（筛选口径 + 多 sha 拼接）。

## v7.8.6（图库容量支持设为 0 表示不限）

问题：图库容量上限 `gallery.max_total_mb` 的配置面板滑块下限是 128MB、上限 20480MB
（20GB），没法设成「不限」。曾有用户想直接填 -1/0 偷懒，但后端 `enforce_lru()`
把配置值直接乘成 `max_bytes`，负数/0 会让 `size <= max_bytes` 恒不成立，反而
走进淘汰分支把非收藏、无标签的图全删光——不是无限，是清空。

改动：
- `image_store.py` 的 `enforce_lru()` 在读到 `max_mb <= 0` 时直接 `return 0`，
  彻底跳过 LRU 淘汰（连回收站也不清）。**0 = 不限容量**，注意自行关注磁盘空间。
- `_conf_schema.json`：`max_total_mb` 滑块下限从 128 放到 0，hint 补充
  「0 表示不限制容量」。现在可在配置面板直接拉到 0。
- `main.py` 两处 stats 展示（`/gallery stats` 指令、`comfyui_gallery` 工具）：
  容量为 0 时显示「上限 不限」而非误导性的「上限 0 MB」。

## v7.8.5（外部调用不再因为构造发送链而崩溃）

问题（跨插件）：萌萌今日老婆批量补图报
「萌绘侧生成失败：绘图工具执行时出错（AttributeError）：
'_HeadlessEvent' object has no attribute 'chain_result'」。

根因：v7.8.4 让「外部调用 + 无会话事件」走无头桩继续出图，但 `_do_draw`
出图后仍会无条件构造一次发送消息链（`event.chain_result(...)`）——那是
AstrBot 真实事件才有的接口，桩上没有，于是 AttributeError 把整张图打挂。

改动：
- 两条出图链路（ComfyUI `_do_draw`、第三方平台 `_do_draw_nai_style`）都接收
  `external`，为真时**直接 `yield None, 路径`、跳过发送链构造**。外部插件本来
  就由调用方自己发图，外层 `is_external` 分支只取路径、不会发送。
- 无头桩补齐 `chain_result` / `plain_result` / `image_result` / `set_result`
  四个接口作为双保险：其它分支若仍走到，也不会再 AttributeError。

验证：
- `tests/test_external_actor.py` 新增两条（桩具备 chain API、两条链路都有旁路）。
- `pytest tests/test_external_actor.py`：7 passed。

## v7.8.4（外部插件调用无会话事件时不再报错）

问题（跨插件）：萌萌今日老婆的批量补图报
「⚠️ 绘图工具未能获取到会话事件，请稍后重试，或直接使用 /img2img 指令」。
根因：批量补图是后台任务，没有聊天事件可传；它会给一个合成事件，但该桩在部分
AstrBot 版本上构造失败就是 None。本插件入口要求
`isinstance(event, AstrMessageEvent)`，不成立就退回 `plugin._last_event`——刚重启
或长期没人说话时那个也是空，于是直接返回上面那句错误。外部调用本来就不需要会话
（不发消息、不取参考图、权限已放行）。

改动：
- 新增 `_HeadlessEvent`：只提供空值与空实现 `send` 的最小桩，带 `_is_headless` 标记。
- `llm_draw` / `llm_img2img` 两处入口：`event is None` 且 `_ext` 为真时改用该桩
  继续出图（打 info 日志）；非外部调用仍然返回原来那句提醒。
- `_do_draw` 不把无头桩写进 `_last_event`——否则原生调用的兜底事件会被替换成
  `session_id` 为空的空壳，反而更容易出现「取不到会话」。

验证：
- `tests/test_external_actor.py` 新增三条（桩存在、两个入口都兜底、桩不进 `_last_event`）。
- `pytest tests/test_external_actor.py`：5 passed。

## v7.8.3（外部插件调用的图库归属：记插件而非触发用户）

问题（跨插件）：萌萌今日老婆通过本插件批量补立绘后，图库里这些图显示的作者是
**某个 QQ 用户**，而不是「萌萌今日老婆」。根因：`_do_draw` 归档成品图时统一用
`event.get_sender_id()` 当作者——外部插件传进来的 event 只是「凑巧触发了这条
命令的用户消息」，与谁产出的图无关，于是插件生成的图全挂在了抽签那位名下。

改动：
- `_do_draw` 新增 `external: bool = False`。为真时作者记
  `user_id = "plugin:<source>"` / `user_name = source`（如「萌萌今日老婆」），
  不再读发送者 QQ；原生指令 / 触发器 / 剧情链路行为不变。
- `llm_draw` 主循环、`llm_draw` 续画循环、`llm_img2img` 三处调用点均把
  `_ext`（`_is_external_call(source, external)` 的结果）传下去，少一处就会漏。
- 同一份 `user_id` 变量也用于参考图归档（配合 v7.8.2 的 `keep_src`），所以
  外部调用传入的参考图同样归到插件名下，不会在「用户」列表里留下触发者。

验证：
- 新增 `tests/test_external_actor.py`（`_do_draw` 声明 external、外部分支不读
  `get_sender_id`、三处调用点都传 `external=_ext`）。
- `pytest tests/test_external_actor.py tests/test_third_party_flags.py`：8 passed
  （`test_boost_skip_llm` 为既有环境性失败，与本次改动无关）。

## v7.8.2（参考图归档只复制、不搬走调用方源文件）

问题（跨插件）：萌萌今日老婆 v0.11.0 的多图参考图生图，生成完成后它
`data/refs/` 里的参考图**全部消失**（绑定还在、卡片显示「文件丢失」）。根因在
本插件：`image_store.archive_image` 是「移动转正」语义，落盘用
`os.replace(src, dest)`——第三方插件把参考图路径传进来时，源图直接被搬进本插件
图库 `refs/YYYY-MM/<sha>.png`。

改动：

1. `archive_image` 新增 `keep_src`（默认 False = 保持原行为）：为 True 时用
   `shutil.copy2` 落盘，**保留调用方源文件**。
2. 图生图 / 图片放大 / 抠图三处**参考图**归档（`source=SRC_USER`）统一传
   `keep_src=True`；成品图（`SRC_GEN`）仍「移动转正」，不额外占空间。
3. `tests/test_image_store_today.py` 新增 keep_src 用例（复制保留源 / 默认仍移动）。

兼容：第三方调用方无需改参数，升级本插件后它们的参考图不会再被搬走；群聊里
自己下载的临时图依旧是移动转正，temp 目录照常 24h 清理。

## v7.8.1（comfyui_img2img 支持多图参考：images 参数）

需求（用户）：萌萌今日老婆的 WebUI 参考图多选（角色详情 / 试画台）要一次喂多张
（同一角色正面 / 侧面 / 背面，靠 Qwen 2.1 等多图工作流生成三视图）。萌绘内部
`_do_draw` 早就支持多张 `init_images`（默认上限 3，`img2img_max_refs` 可调 1~8，
`TextEncodeQwenImage21` 的 `images.image_N` 会逐路注入），缺的只是
`comfyui_img2img` 这个跨插件入口——签名只有单值 `image`。

改动：

1. `llm_img2img` 新增 `images: list`（`array[string]`）：与 `image` 合并去重，
   顺序 = `image` 在前、`images` 依次在后（多图工作流里「图1/图2/图3」按此对应）。
   Args 段同步登记（LLM 也能在用户明确要多图参考时使用）。
2. 解析失败的条目逐张 WARN 跳过，不影响其余图；拿到任一张就视为「显式图生图」，
   不再从事件里兜底取图（与单图 `image` 的行为一致）。
3. 上限仍走原有逻辑：工作流条目 `max_refs` 优先，否则全局 `img2img_max_refs`
   （默认 3），超出截断并提示。

兼容：旧调用方只传 `image` 完全不受影响；旧版萌绘（< v7.8.1）收到 `images`
会报 TypeError，萌萌今日老婆侧已做「降级单图重试」，不会把出图打挂。

## v7.8.0（comfyui_img2img 补顶层 width/height，与 comfyui_draw 契约对齐）

需求（用户）：萌萌今日老婆插件要在图生图时生成三视图/四视图底稿（横版/方形构图），
但 `comfyui_img2img` 此前没有顶层 width/height——尺寸只能写进 `prompts` 的每一项，
跨插件调用很别扭。

改动：

1. `llm_img2img` 新增顶层 `width` / `height`（`prompts` 逐项值优先于顶层）；
   Args 段同步登记（LLM 可见：用户明确要求尺寸/比例时才会用，与 comfyui_draw 一致）。
2. **语义不变**：图生图的宽高只对带「尺寸来源开关」的工作流（如 Qwen 2.1 Edit，
   配 `custom_size` 或工作流配置的「尺寸开关」）生效——普通图生图的 latent 来自
   参考图编码，宽高本来就不参与，传了只是被忽略（日志有说明）。

跨插件影响：第三方（萌萌今日老婆 v0.7.3+ / 星语等）可统一用顶层 width/height +
custom_size 控制图生图尺寸；旧版调用方（往 prompts 里塞尺寸的）不受影响。

## v7.7.100（尺寸开关支持**调用级动态覆盖** + 全局尺寸硬上限）

需求（用户）：上一版「尺寸开关」只有工作流条目上的静态配置（默认关），第三方插件
想给 Qwen 2.1 Edit 这类工作流临时改尺寸就得先改配置。希望：配置只当默认值，调用方
传参就能临时打开/关闭；而且**开了就必须给得出尺寸**；另外要有「最大尺寸」的全局配置
和边界限制。

实现：

1. **三态动态开关**（`workflow_builder.decide_custom_size`，纯函数可测）：
   优先级 `调用方传参 > 工作流配置（默认值）> 旧行为（显式传尺寸才拨）`；
   工作流里没有尺寸来源开关、或本次不是图生图时一律不生效（没东西可拨）。
   日志会写明依据（`【宽高】 自定义尺寸：开（依据=调用方传参）`），不再靠猜。
2. **入口**：`comfyui_draw`（`llm_draw`）与 `comfyui_img2img`（`llm_img2img`）
   新增 `custom_size: true/false`；`prompts` 的每一项也可单独写（逐项 > 调用级 > 配置）。
   参数**刻意不写进 docstring 的 Args 段**——和 `external` 同款，LLM 看不到，
   避免它自作主张改尺寸；只给第三方插件用。
   容忍字符串（`"true"/"1"/"开"`，空串/`auto`/`默认` 视为「未传」，见
   `_coerce_opt_bool`）。
3. **开了就必须有尺寸**：`custom_size=True` 且没传宽高/比例词时，用工作流条目的
   `default_width/height`（那也是配置者定下的尺寸）；连默认宽高都没有才拒绝出图并
   回一句「没给出尺寸」（不再静默按 512 兜底）。
4. **全局尺寸硬上限**（配置 → 尺寸比例预设与上限）：`size_max_side`（最长边 px）、
   `size_max_mp`（总像素 MP），默认 0=不限制。作为**最后一道边界**，无论尺寸来自
   调用方传参 / 比例词 / 工作流默认，超限一律等比收缩（向下对齐 16、不低于 64），
   挡住第三方误传 4096² 之类直接爆显存。
   完整链路顺序：比例词 → 用户传参 → 工作流默认 → lock_size（仅文生图）→
   工作流「最高支持档位」降级 → 工作流「最大宽/高」→ **全局硬上限** → 注入。

用法（第三方插件）：

```python
await plugin.llm_img2img(
    event, image="/path/ref.png", img2img_workflow="qwen2.1-edit",
    prompts=[{"prompt": "换成夏日海边连身泳装", "width": 832, "height": 1216}],
    custom_size=True, source="<插件标识>", external=True,
)
```

测试：`tests/test_workflow_v7.py` 新增第 25 组（三态决策 8 种组合 + 硬上限
「不限/未超限原样/长边收缩/总像素收缩/对齐」），25 组全过；`test_multi_ref`、
pyflakes 静态检查（11 文件）全过。

## v7.7.99（节点定位加固：解析注记自动升级到当前解析器 + 提示词写入点体检）

起因：用户问「其他插件调用这个工作流会不会也把节点找错」——他前一天刚遇到提示词
节点被指错的问题。排查结论分两半：

**① 定位逻辑本身只有一套。** 原生指令、LLM 工具、第三方插件调用全部汇进
`_do_draw`，正/负向、宽高、图输入、LoRA/CLIP 锚点、采样器全部读 `wf` 上由
`_load_from_base` 注水的 `roles` 字段，不存在「第三方一套、原生一套」的分叉；
第三方多传给不了节点级的控制权，只会影响提示词文本与是否带参考图。

**② 但 roles 是「上传当时」算好存进数据库的**（`base_workflows.roles_json`），
出图时直接读库里那份，**不会**每次重新解析。于是解析规则升级后（v7.7.91 切换分支
按生效侧定位、v7.7.12 资源名字段安全网、v7.7.93 开关侧宽高…），老记录里的注记仍是
旧逻辑的产物 —— 节点指向未生效分支、编码器连线、`PreviewAny` 之类，于是提示词写进去
等于没写，日志却一切正常。**这才是「提示词节点弄错」的真正根因，而且与调用方无关，
换成第三方插件调用同样会错**（也因为同一个原因，用户手动点过「重新解析」就好了）。

修复：

1. **解析器版本号** `workflow_parser.PARSER_VERSION`（往后改任何定位规则都必须 +1，
   注释里写死了这条纪律）。`base_workflows` 新增 `parser_ver` 列（缺列迁移）。
2. **自动重解析**（`workflow_store`）：
   - 启动时 `_reparse_outdated()` 把 `parser_ver` 落后的存量记录一次性重算并打日志
     （「解析器升级 → 已自动重解析 N 条」），用户不用再手动点「重新解析」；
   - `get(with_json=True)` 再加一道就地兜底（出图路径就是它），保证哪怕漏迁移也拿到
     当前规则算出的注记；
   - `import_json_ex` / `reparse` 同步写入 `parser_ver`；`reparse` 改走内部
     `_reparse_record`，不再经 `get()` 造成「自动重算 + 手动重算」跑两遍。
3. **写入点体检**（`workflow_builder.inspect_text_target` + `main.py` 正向/负向注入前）：
   `set_text_node` 塞错地方也会返回 True，历史上这种失败完全静默。现在注入前先判定
   节点是否存在、目标输入是否为**连线**（指向编码器/中转节点时写入会断开上游），
   可疑就在日志里喊出来并提示去「基础工作流」重解析——第三方调用时也能一眼定位。

测试：`tests/test_workflow_v7.py` 新增第 24 组——造一条「注记指向编码器连线 + 版本 0」
的脏记录，验证读取时自动纠正为 `459:484.on_false`、`parser_ver` 被补齐、store 重开时
启动迁移生效，以及写入点体检对「连线 / 节点不存在 / 正常字面量」三种情况的判定。
24 组全过；`test_baseworkflow_meta`、`test_multi_ref`、`test_matting`、
pyflakes 静态检查（11 文件）全过。

## v7.7.98（Qwen2.1 Turbo Edit 模板：尺寸开关入库 + 新建工作流可配置，默认关）

需求：用户上传了 ComfyOrg 的 **Qwen-Image 2.1 Turbo Edit** API 工作流
（`workflow/qwen2.1-turbo-edit-api.json`），要求核对插件能否解析并使用，并把工作流里
那个「尺寸开关」解析出来——目前文件里是**关**的，希望以后能在「新建工作流」里配置：
开走自定义尺寸，关就走工作流自身逻辑，默认关。

解析实测（用真实文件跑 `parse_workflow` + 各注入函数，结论是**能用**）：

| 角色 | 结果 |
| --- | --- |
| 正向提示词 | `459:484.on_false`（ComfySwitchNode；`switch=false` 的生效分支，`on_true` 连的是 LLM 提示词增强 `TextGenerate`） |
| 负向提示词 | `459:474.negative_prompt`（`TextEncodeQwenImage21` 一体编码器） |
| 参考图 | `470 LoadImage` → `509 ImageScaleToTotalPixels(1.25MP)`（预处理缩放也已识别） |
| 宽高注入点 | `459:456 EmptyLatentImage`（开关的自定义尺寸侧） |
| 尺寸开关 | `459:468 ComfySwitchNode`，`switch=false` → 编码器 latent（跟随参考图） |
| 采样链 | CFGGuider `459:507` + SamplerCustomAdvanced `459:505`（cfg=1、euler、8 步 ManualSigmas） |
| 保存 | `461 SaveImageAdvanced` |

同时明确该模板的**不可覆盖项**（本来就没有对应字段，插件会告警而不是硬改）：
步数与调度器（走 `ManualSigmas` 字符串调度表）、重绘幅度（无 denoise 字段）。

本次改动：

1. **尺寸开关入库**（`workflow_parser.py` 新增 `_find_size_switch`）：解析出
   `roles["size_switch"] = {node, field, default, empty_side, custom_node/custom_class,
   ref_node/ref_class}`，`default` 记录 JSON 里的当前值，供表单提示；与
   `workflow_builder.find_size_switch` 同规则（两处必须一致）。
2. **新建工作流可配置**（`_conf_schema.json` + `WorkflowsView.vue` 尺寸 tab）：新增
   「尺寸开关（自定义尺寸）」布尔项 `size_switch`，默认关；旁边显示基础工作流里开关
   节点与文件当前状态，没有开关的工作流该项禁用。
3. **运行时以配置为准**（`main.py` 尺寸决策三段兼容）：
   配置=true → 恒拨向 EmptyLatentImage（默认宽高/用户传参都生效）；
   配置=false → 恒跟随工作流自身逻辑，尺寸请求忽略并记日志；
   条目缺该键（历史数据）→ 沿用 v7.7.39 的「显式传尺寸才拨」旧行为，不破坏老工作流。
   `_load_from_base` 会打一行【尺寸】日志，说明基础图开关状态与本条目的配置。
4. **CLIP 源兜底**：`TextEncodeQwenImage21` 类名不含 clip/text/encode，旧规则一个都
   命中不了 → `clip_src` 恒为 None（LoRA 完整模式拿不到 clip 锚点）。现在第一轮
   定位失败时改按「谁吃 `clip` 输入」反推，与类名解耦。
5. **多参图选中条件节点而非聚合节点**（`workflow_builder.find_multi_image_node`）：
   `images.image*` 这个字段名 `BatchImagesNode` 也在用（喂 LLM 增强的
   `TextGenerate.image`）。旧逻辑槽位相同时**只靠 JSON 键顺序**决胜负——导出顺序一变
   就会选中聚合节点，多张参考图被接进没人读的分支，采样只看得到图 1（表现为「多图
   不生效」）。改为「编码/条件节点优先 → 槽位多的优先 → 顺序兜底」，解析器侧的
   `multi_image` 标识同步同规则。
6. **顺带修复一处必炸的 NameError**（`main.py` LoRA 补全分支）：`lib_keys = list(lib.keys())`
   里的 `lib` 在 `_do_draw` 里根本不存在（只在 `_loras_of` 内定义）。用户点名的 LoRA
   既不在工作流、也不在全局库时，这行会直接 NameError 炸掉整次出图，本该给出的
   「库里没有这个 LoRA」提示永远看不到。已改为 `self._lora_lib_index()`。
   由 `tests/test_static_lint.py`（pyflakes）发现。

测试：`tests/test_workflow_v7.py` 新增第 23 组——直接读仓库里的真实模板，断言
正/负向写入点、宽高注入点、尺寸开关（默认关/自定义侧/参考图侧）、`clip_src`、
保存节点、采样链与默认参数，并验证「开关关→不写 EmptyLatentImage、开关开→拨动并
写入 1024」以及 `BatchImagesNode` 顺序在前时仍选中编码器。23 组全过；
`test_multi_ref.py`、`test_size_helpers.py`、pyflakes 静态检查（11 文件）全过。

## v7.7.97（MOSS 身份来源分层：未绑角色卡时由 LLM 知识自动补全，danbooru 路线说明）

用户反馈：MOSS 多人场景为什么要求先绑角色卡，能不能 LLM 自动获取、或用
danbooru 获取后筛选。

调研结论（已向用户说明）：
- danbooru 客户端（`danbooru_client.py`）返回的是**标签串**（tags_sfw），无分类、
  无外观字段；且角色 tag（如 `aemeath (wuthering waves)`）对 SD/Anima 系意味着
  完整外观（模型训练时学过），但 **MOSS 是自然语言模型，tag 只是个名字**，
  拿不到发色/瞳色/服装；danbooru 的通用外观标签不与角色绑定，筛出来有张冠
  李戴风险。→ danbooru 路线对 MOSS 只能规范「名字+作品」，不够用。
- LLM 自身知识是唯一现实的自动来源，但有记错/不稳定的风险。

实现（身份来源分层，规范 `skills/moss-image/moss-image.md` 新增 3.5 节）：
1. 有角色卡资料 → 逐字采用（不变，最稳）；
2. **未绑卡 → 改写 LLM 按自身知识写全量身份锚定**，三条纪律：点名用「规范英文名
   （作品名）」形式（防张冠李戴，不确定作品归属宁可不写）、只写有把握的特征
   （没把握的项不编具体值，但已写的值全局一致）、不把 A 角色特征安到 B 角色头上；
   冷门/原创角色只用用户给出的特征，缺项留空不编造。
3. `_rewrite_to_moss_llm` 任务文本：无卡资料时显式告知 LLM 走 3.5 节自身知识补全。
4. 多人 Layout 且未绑卡时打一条 info 日志（外观由模型知识生成；想更稳可去角色卡
   页补锚点）——提示而不强制。
5. 底模库 Moss-Image 描述同步该口径。

测试：`test_moss_prompt.py` 规范文档要素断言补 3.5 节关键词，6 组全过。

## v7.7.96（MOSS-Image 提示词规范：JSON Layout 双档 + 多人一致性协议，专治角色互串）

需求：用户用 MOSS-Image（复旦 OpenMOSS 5B）画多人/漫画时「角色总和原著不搭、
多人容易串（两人合一、发色/瞳色/饰品互串）」。用户提供了一份效果很好的四格
漫画提示词（爱弥斯 × 达妮娅）作为范本，并要求先全网调研再实现。

调研结论（官方模型卡 / USERGUIDE_ZH / 官方 Prompt Enhancer skill / 社区教程）：
MOSS-Image 原生支持三种输入——自然语言、Tag 串、JSON Layout；Layout 用
`summary.caption + items[]（label=character/object/text、caption、text、bbox）+
bbox_coord_space=abs_centralized + bbox_format=yxyx`，坐标以画布中心为原点的
绝对像素、y 在前；SFT 版才支持 Layout；Euler + shift 5 + CFG 3（短词 3–6）+
50 步（DMD 8 步 LoRA 走 CFG 1）；分辨率 16 倍数、1M/1.5M/2M；负向
`nsfw, worst quality, bad anatomy, watermark, jpeg artifact`；Tag 序
Quality→Score→Meta→Year→Character→Series→Artist→General；英文描述效果最好、
画面文字逐字保留原语言。

实现（规范文档 `skills/moss-image/moss-image.md`，用户可直接改文件替换）：

1. **双档输出**：A 档 caption（单主体/简单场景，身份锚定句式）；B 档 JSON Layout
   （多主体/漫画分格/海报/对白气泡/精确文字摆放）。模式判定写在规范里。
2. **多人一致性协议**（治串角色五件套）：summary.caption 为每个角色写全量身份
   （发色/发型/瞳色/服装/标志性饰品）+ 全局左右位置声明；**每个 character 条目
   重写完整身份**并以位置短语开头；caption 末尾写死一致性指令句；对泡泡泡尾巴
   指向说话人；禁止把任一角色特征写进另一角色条目。
3. **坐标配方**：规划画布固定 1024×1024（±512），附单格/两格/四格/三格/六格的
   可直接使用的 bbox 表；出图端按实际尺寸**等比缩放 bbox 并重新注入**
   （`_rescale_moss_layout`，abs 坐标不随尺寸伸缩，否则用户改尺寸/说「竖版」
   版面整体偏移）。
4. **角色卡身份注入**：`_moss_char_context` 把用户点名的角色卡锚点（英文外观
   标签）原样注入改写上下文——「和原著一模一样」靠这个，LLM 不再凭记忆编外观。

主程序接线（`main.py`）：

- `_is_moss_image`（底模库 name/keywords/file_name、工作流 base_model、基础工作流
  model_file 三路兜底识别 MOSS 家族）+ `_is_moss_layout_request`（意图词，或同时
  点到 ≥2 个角色卡角色——多人同框是串角色最高发场景，没说「漫画」也走 Layout）。
- `_resolve_prompt_plan` 新增 `moss` 计划；`prompt_skill` 配置项与 schema 新增
  `moss-image` 显式选项（不给 MOSS 底模也能强制挂载）。
- `_llm_refine_prompt` 新增 `_try_moss` 分支（原生 + 第三方两条路径）；
  `_need_prompt_refine` 闸门同步（Layout 意图/含中文/语种契约不符才进，纯英文
  简单需求不折腾）。
- **JSON 保护闸**：`_looks_moss_layout` 识别出 Layout 后，跳过全部标签系手术——
  提示词扩写/画质前缀、角色卡锚点追加、LoRA 预设/触发词追加、角色 LoRA 对齐/
  剥除/分组、多人计数清理（这些按逗号标签语法解析，会把 JSON caption 打穿）。
- 规范文档含完整范本（2×2 四格双人漫画）+ 参数速查 + 避坑清单（yxyx 顺序、
  中心原点、W/H 一致、text 项必须带 text、框别重叠等）。

测试：新增 `tests/test_moss_prompt.py` 6 组（意图判定/JSON 识别/bbox 缩放与
钳制容错/规范文档与示例合法性/schema 与底模项/解析器回归），全套通过；
workflow_v7（22 组）/ 多参图 / 抠图 / 放大 / 提示词护栏回归无变化。

## v7.7.95（底模库默认项「升级自动补齐」：新默认项自动出现，删掉的不复活）

问题：v7.7.94 在默认底模里加了 Moss-Image，但用户「配置项」页看不到——底模库
此前只有「完全空库才自动播种」，已有安装的库非空，新默认项只能靠手动点
「↻ 补充默认底模」按钮补，入口不显眼，基本等于没加上。

修复（`basemodel_store.py`）：新增 `seed_meta` 表记录「已播种过的默认项名单」，
`_seed_defaults` 每次初始化都跑，语义改为：

- 名字不在名单里且库中也没有 → **新版本新增的默认项，自动补上**并记录；
- 名字在名单里但库中没有 → 用户删过的，**不复活**；
- 库中已有同名（播种过或用户自建）→ 不动，仅确保进名单。

老库首次迁移会把当前所有默认名写进名单（升级前删掉的默认项会随本次升级
补回一次，此后删除即生效，与手动按钮同口径）。手动「补充默认底模」按钮保留、
行为不变（显式找回用）。

`main.py`：reload 之后重建 `self.basemodels` 实例——它是在 reload 之前用旧类
创建的，`_init_db` 早已跑完，不重建就走不到新播种逻辑（WebUI 两条通道的
WebUIApi 本就重建+懒加载底模库，拿得到新代码；这里兜底 main.py 自己的实例，
保证出图侧读到的底模信息同步更新）。

效果：升级到 v7.7.95 并重载/重启插件后，Moss-Image 自动出现在「配置项」页，
无需任何手动操作。

测试：`test_workflow_v7.py` 第 9 组扩充（升级新增默认项自动补齐 / 删除不复活 /
手动 reseed 可找回），22 组全过。

## v7.7.94（兼容 MOSS-Image 8 步加速模板：修 StringConcatenate 拼接提示词的写入点 + 底模库新增 Moss-Image）

需求：用户上传 MOSS-Image（复旦 OpenMOSS）8 步加速模板
（logs/moss-image-8步加速.json）。模板主体是经典结构（UNETLoader →
ModelSamplingAuraFlow shift5 → 内置 DMD 8 步 LoRA → KSampler），但正向提示词
走 `StringConcatenate` 拼接：`PrimitiveStringMultiline(固定质量词) + delimiter +
PrimitiveStringMultiline(主体提示词)` → CLIPTextEncode。

Bug：文本写入点上溯停在拼接节点上，唯一的字符串字段是 `delimiter`（", "）——
用户提示词会被写进分隔符，最终出图提示词变成「质量词+用户词+主体词」全串在
一起（实测落点 `StringConcatenate.delimiter`）。

修复（`workflow_parser.py` `_resolve_text_write_node`）：识别字符串拼接节点
（类名含 concatenate/concat，或 string+combine/merge/join/append）时不停留，
沿其字符串连线上溯并取**最后一条**（拼接把可变内容拼在末尾，即「主体提示词」
那路），落到真正的文本源节点。注入后最终提示词 = 固定质量词 + 用户提示词，
拼接结构原样保留。已按官方 USERGUIDE_ZH 核对口径：自然语言与 Tag 混合、
英文优先、Tag 序 Quality→Score→Meta→Year→Character→Series→Artist→General、
Euler + shift 5、SFT 基座 CFG 3.0（≥50 步）/ DMD 8 步走 CFG 1、宽高 16 的
倍数、总像素 1M/1.5M/2M 最佳。

底模库（`basemodel_store.py` `DEFAULT_BASEMODELS`）：新增 **Moss-Image**
（keywords moss/moss_image/mossimage，natural 风格，英文优先）。新装自动播种；
已有安装到底模库页点「补齐」即可获得，之后上传该模板会自动关联到底模
（`moss_image_sft_int8_convrot.safetensors` → Moss-Image）。

模板其余能力实测：内置 DMD LoRA 保护（用户 LoRA 只新增不覆写）、
AuraFlow 穿透回溯主模、种子/步数/cfg/宽高/负向/放大注入全部正常。

测试：`test_workflow_v7.py` 新增第 22 组（拼接写入点 + 底模关联断言），
22 组全过；抠图/放大/多参图回归无变化。

## v7.7.93（兼容 ComfyOrg Qwen-Image 2.1 Turbo 图生图模板 + 修 latent 走切换节点的宽高注入缺陷）

需求：用户上传 ComfyOrg 的 Qwen-Image 2.1 Turbo **图生图** 模板
（logs/【ComfyOrg】qw21-turbo-i2i.json）。解析本身已能通过（自定义链 +
LoadImage → kind=img2img），但暴露一个**通用缺陷**：

`latent_image` 指向 `ComfySwitchNode`（参考图 latent / EmptyLatentImage 二选一，
Qwen 2.1 Edit 与这个 Turbo i2i 模板都是这个结构）时，宽高注入点记的是**开关节点**
——它没有 width/height 字段。v7.7.39 的「尺寸来源开关」只负责拨开关，注入目标
一直是错的：用户显式传尺寸 → 开关拨到 EmptyLatentImage 侧，宽高却写进开关节点，
自定义尺寸静默失效。

修复（`workflow_parser.py` 宽高节点解析）：latent_image 落点是切换节点时，
解析到 `EmptyLatentImage` 那一侧作为宽高注入点（两侧都不是时保持原样，
行为不变）。这个修复同时惠及既有 Qwen 2.1 Edit 模板（tests 的 QWEN_MULTI）。

真实 i2i 模板全链路实测通过：参考图注入 LoadImage（编码器 `images.image_1`
与 BatchImagesNode 双下游自动跟上）、尺寸开关识别/拨动/宽高写入、多参图
扩节点、种子随机、cfg、LoRA（穿 QwenImage21Cache 改接）、放大链注入、
正/负向提示词。图生图口径与 t2i 一致：提示词/LoRA/放大/种子/宽高可注入，
步数/调度器/重绘幅度不可（ManualSigmas 调度表），请求了会告警不静默
（v7.7.92 已覆盖步数/cfg/种子，本版补 denoise 告警）。

测试：`test_workflow_v7.py` 新增 20/21 两组（i2i 解析 + i2i 运行时），
扩充到 21 组；`test_multi_ref.py` 补 latent 开关解析回归断言；
抠图/放大/多参图回归全过。

## v7.7.92（特有工作流覆盖注入「不静默失败」告警 + 口径确认）

用户口径确认（2026-10-24）：特有工作流（如 ComfyOrg Qwen-Image 2.1 Turbo 模板）
**不追求通用兼容**，能注入「提示词 / LoRA / 放大模型 / 种子 / 宽高」即够用。
已在真实模板上逐项实测通过：正向→`ComfySwitchNode.on_false`（switch=false
生效分支）、负向→`TextEncodeQwenImage21.negative_prompt`、LoRA→UNETLoader 后
链式插入并自动改接 `QwenImage21Cache.model`、放大→VAEDecode 与保存节点之间
注入放大链、种子→`RandomNoise.noise_seed`、宽高→`EmptyLatentImage`。
另支持 cfg（CFGGuider）与采样器名（KSamplerSelect）覆盖。

明确不支持：步数 / 调度器——8 步采样走 `ManualSigmas` 调度表（字符串），
没有 `steps` 字段，硬改会破坏模型自身采样调度。但「填了不生效」不能静默：

1. `_apply_base_overrides`：采样器/调度器覆盖目标节点写不进去时 WARN
   （自定义采样链场景）。
2. `_do_draw`：steps/cfg 注入一个节点都没改动时 WARN（注明请求值）。
3. `_do_draw`：显式要了种子（--seed / fixed_seed）却没有任何节点带上时 WARN。

三条都只在「显式请求了注入却没生效」时触发，正常出图零噪音。

## v7.7.91（解析器兼容自定义采样链：CFGGuider + SamplerCustomAdvanced）

需求：用户上传 ComfyOrg 官方的 Qwen-Image 2.1 Turbo 模板
（logs/【ComfyOrg】qw21-turbo-t2i.json）被拒：「要求恰好 1 个采样器节点
（含 model/positive 输入），实际 0 个」。

根因：该模板用「CFGGuider + SamplerCustomAdvanced」组合采样——
`model/positive/negative` 全挂在 CFGGuider 上，SamplerCustomAdvanced 本体只拿
`guider/noise/sampler/sigmas/latent_image`。经典判定 `_is_sampler`（类名含
sampler 且带 model/positive）两头落空 → 数到 0 个采样器 → 拒绝。种子在
RandomNoise.noise_seed、采样器名在 KSamplerSelect.sampler_name，也都不是
「类名含 sampler」的节点。

兼容方案（经典路径零改动，既有工作流解析结果逐字节不变）：

1. 解析器 `workflow_parser.py`：
   - 新增 `_is_guider` / `_custom_sampler_stack`：**仅当经典采样器为 0 个时**
     才尝试识别自定义采样链（1 个吃 guider 输入的 sampler 类节点 + 1 个
     CFGGuider，且 guider 输入确实连到该引导器）；多引导器/多采样器/连线断
     都给明确错误，不静默带病入库。
   - 识别成功后走**同一套后续逻辑**：model/positive/negative 取引导器、
     latent_image 取采样器本体，正负向/宽高/保存/主模（穿透 QwenImage21Cache
     回溯 UNETLoader）/LoRA/清理全部复用。`roles["custom_stack"]` 留档
     （guider/sampler/noise/select/sigmas），`roles["sampler"]` 指向
     KSamplerSelect（sampler 覆盖唯一有意义的写入目标）。
   - `sampler_defaults` 按节点归位：cfg←引导器、sampler_name←选择器、
     seed←噪声节点；steps/denoise/scheduler 无字段可写记 None
     （绝不写坏 ManualSigmas 调度表）。
   - 文本写入点上溯遇切换节点（ComfySwitchNode）时按 `switch` **当前值**
     选分支：false→on_false 字面量（即写入点），true→沿 on_true 连到
     TextGenerate.prompt。旧逻辑无脑沿第一条连线上溯，会把提示词写进
     未生效分支、界面毫无变化。
2. 运行时 `workflow_builder.py`（三处类名匹配扩展，只增不改）：
   - `randomize_seed` 认类名含 `noise` 的节点 → RandomNoise.noise_seed
     会被随机化/固定（否则自定义链每次出图完全重复，fixed_seed 也失效）；
   - `set_sampler_params` 认类名含 `guider` 的节点 → CFGGuider.cfg 覆盖生效；
   - `get_sampler_defaults` 同样认 guider → 出图卡片 CFG 胶囊有值。
   经典工作流没有这两类节点，行为不变。

验证：真实模板文件全链路通过（解析无错；正/负向/宽高/种子/cfg/采样器名
注入全部落到正确节点）；`tests/test_workflow_v7.py` 扩充到 19 组
（新增：自定义链解析、运行时手术、switch=true 分支、异常拒绝），
既有 15 组 + 抠图/放大/底模回归全部通过。

## v7.7.90（出图工作流列表新增「导出 JSON」）

需求：v7.7.89 给了 LoRA 库与基础工作流库导出，但「工作流」页（出图工作流，
配置 `workflows` 键）没有导出——本次补上。

前端（`WorkflowsView.vue`）：工具栏加「导出 JSON」按钮（仅新版模式显示，
旧版工作流页不显示），把当前加载的出图工作流整表（config.workflows）导出为
`workflows_export_<时间戳>.json`（`kind: comfyui_anima_workflows`），
纯前端完成、无新后端接口。

口径说明：新版工作流通过 `base_id` 引用基础工作流，本导出只含引用关系与
语义覆盖配置（采样器/放大/清理/保存格式/LLM 说明/LoRA 等），**不含基础
工作流本体**——完整备份需与「基础工作流」页的「导出 JSON」配合使用，
成功提示里也已注明。

## v7.7.89（LoRA 库与基础工作流库新增「导出 JSON」）

需求：此前 WebUI 的「备份」只有图库数据库（gallery.db），LoRA 库与 v7.0.0 新版
基础工作流库没有任何导出手段——换机/重装时这两块数据只能手动翻配置文件和
`workflow.db`。本次给两个库分别加一键导出，产物为 JSON 文件。

后端（`webui_api.py`）：

1. 新增 `GET /baseworkflows/export`（`baseworkflows_export`）：一次导出基础工作流库
   全部记录，含元数据（name/file_name/sha256/C站链接/描述/底模关联/时间戳）+
   原始工作流 JSON（`workflow` 字段，已解析成对象；单条 JSON 损坏时降级为
   `workflow_raw` 保留原文，不阻断整体导出）+ 解析注记 `roles`。
   路由同步注册进 `ROUTE_METHODS`；独立 WebUI 通道
   （`standalone_webui.py` 的 `_api_lora_translate` 映射表）补上同名映射，
   两条通道都能用。
2. LoRA 库不走后端：其数据本就存在插件配置 `loras` 键里（两条通道的
   `GET /config` 都能完整读到），导出在纯前端完成，无需新接口。

前端（`webui-src`）：

1. `BaseWorkflowsView.vue`：工具栏加「导出 JSON」按钮，下载
   `baseworkflows_export_<时间戳>.json`（`kind: comfyui_anima_base_workflows`）。
2. `LorasView.vue`：工具栏加「导出 JSON」按钮，把当前加载的 LoRA 整表
   （config.loras）导出为 `loras_export_<时间戳>.json`
   （`kind: comfyui_anima_loras`），空库时提示不导出。

说明：本次只做导出，导入（回灌）后续按需再加；基础工作流导出文件里每条
都带原始 `workflow` JSON，临时需要恢复时可走页面上传逐条入库。

## v7.7.88（comfyui_loras 查找受「别名查询」开关控制 + 版本排序：精确名→无后缀→升序）

用户实测（2026-10-15 11:31 日志）：别名/关键字查询已关，但 LLM 调 `comfyui_loras
keyword='清宵'` 的结果里 **清宵2 排在 清宵 前面**（清宵2 的关键字字段写着「清宵」，
旧逻辑按「名称+关键字」匹配且按库序输出）→ LLM 照抄第一条 → 又拿成清宵2。

修复（用户定则：只允许 LoRA 名字搜索、全命中、优先不带数字后缀、其次从 1 递增）：

1. **查找范围受 `lora_alias_lookup` 开关控制**：关=只按名称匹配（关键字字段完全不
   参与，此前该开关只挡了查库索引、没挡这个 LLM 工具的搜索）；开=名称+别名。
   宽松兜底匹配同步受控。
2. **命中结果排序**：①名称精确命中最前 → ②不带数字后缀优先 → ③数字后缀按数值
   升序（清宵、清宵2、清宵3…）。LLM 倾向照抄列表第一条——第一条必须是最可能
   想要的原版。
3. 工具 docstring 同步说明排序规则，提示 LLM「默认取第一条」。

测试：`tests/test_prompt_guard.py` 新增 38（开关关=纯名称匹配+排序断言；查「清宵2」
精确第一；开关关时关键字走宽松兜底；开关开时关键字参与精确匹配），全套 39 项通过。

## v7.7.87（日志降噪：库名自检压 DEBUG、多角色触发词拦截降 INFO）

用户反馈（2026-10-15）：「我都把 lora 关键字/别名查询的配置给关了，为啥还是会出现
这种情况」——指的是每次出图都打的 WARN：

```
【LoRA】 名称歧义告警：…「清宵」↔「清宵2」… 建议给其中一个改名…
```

澄清 + 修复：

1. **该提示与「别名/关键字查询」开关无关**：它是 v7.7.77 的**库名自检**，只两两比对
   库里的名称（库里同时存着「清宵」和「清宵2」两条 → 必然提示），不看关键字、
   不看别名、不受任何开关影响。关掉开关它照打，属于纯噪音；
2. 它也**不是故障**：查询顺序是精确名 → 别名（受 `lora_alias_lookup` 控制）→ 唯一
   模糊（纯名称）。用户原话点名「清宵」必精确命中清宵本尊（log6 已验证），同系列
   多版本是有意存放的；
3. 处理：库名自检从 WARN 压到 **DEBUG**（日常日志彻底不出现，需要排查时再开
   DEBUG）；「多角色/多人模式触发词不全局追加（防串味）」从 WARN 降到 **INFO**
   并把措辞改成行为说明（这也是正常防串味行为，不是告警）。
   用户此前多次把 INFO/WARN 当「出问题了」的信号——本轮把两条纯行为说明的
   级别全部纠正，日志里剩下的 WARN 只会是真的需要处理的问题。

测试：纯日志级别/措辞调整，无行为变化；全套 38 项通过。

## v7.7.86（触发链路与启用决策不同口径——同系列近名剔除只做了一半）

用户实测（log6，2026-10-15）：LLM 传 `loras=['清宵2:1.0','达妮娅2:1.0']`、用户原话
点名「清宵和达妮娅」。启用决策正确（`用户原话已点名同系列 LoRA，忽略 LLM 指定的
「清宵2」`，实际加载 清宵/达妮娅 的文件），**但触发链路没同步剔除**：
`_char_lora_triggers` 收 `lora_map ∪ 原话点名` = 清宵2+达妮娅2+清宵+达妮娅 **4 个角色**。
连锁后果：

1. 对齐：分组里的 `qingxiaowuwa` 恰好「对上」清宵2 的触发词 → 判「无不一致」
   → **不替换**，日志打出自相矛盾的 `启用 清宵2, 达妮娅2, 清宵, 达妮娅…未找到可替换
   的角色标识`——实际加载的是清宵，点名的是清宵2，出图张冠李戴（v7.7.70 修的那类
   事故换个形态复发）；
2. 身份锚点按 4 个触发词联网校正（两套触发词各查一遍）；
3. 「多人混合式」`分组数 2 与角色数 4 不一致` → 放弃改写；
4. 装扮预设也找不到 `qingxiao \(wuthering waves\)` 的分组 → 清宵的装扮没注入。

修复：`_char_lora_triggers` 收集 `lora_map` 名字时与 `_do_draw` 启用决策**同口径**——
该名字不是原话点名、且与某个原话点名的 LoRA 互为近名（互为包含）→ 同步剔除并打日志
`触发链路同步忽略「清宵2」`。一处修复全链路生效（形象剥除 / 触发词对齐 / 身份锚点 /
混合式改写 / 装扮预设分组定位都经它）。此例中对齐随即正确执行：
`(qingxiaowuwa:1.25)` → `(qingxiao \(wuthering waves\):1.25)`，达妮娅组核心相认不动，
角色数回到 2，混合式改写与清宵装扮注入恢复工作。

测试：`tests/test_prompt_guard.py` 37 补 ④（log6 场景：lora_map=清宵2/达妮娅2 +
原话点名 → `_char_lora_triggers` 只剩 清宵/达妮娅，对齐替换正确），全套 38 项通过。

## v7.7.85（分组内激活词与实际启用 LoRA 对不上——对齐函数三个 bug 静默失效）

用户实测（2026-10-15）：`(qingxiaowuwa, hair stick, sword:1.25)`——用的是「清宵」
LoRA，括号内写的却是「清宵2」的触发词 `qingxiaowuwa`。`_align_character_lora_triggers`
本该把写错的标识换成本次真正启用的角色 LoRA 触发词，却**静默原样返回**（不报错，
所以此前一直没发现）。三个 bug 叠加：

1. 分组正则 `\(([^()]*:...)\)` **不支持转义括号**——`(Denia\(wuthering_waves\)...)` 含
   `\(`/`\)`，正则匹配不到 → 只数到 1 个分组 → `len(_groups) < 2` 直接 bail（同 v7.7.84
   那个「2 个被数成 1 个」的根因）；
2. **「已点名就别动」的守卫用错了 token 列表**——拿扁平展开的全部触发词（含
   `full body`/`blue hair`）判断，提示词里 ANY 一个 token 出现就 bail，outfit 词一出现
   整个不对齐；
3. **顺序配对用了扁平 token 列表** `_chars[_ci]`，清宵触发词拆成十几个 token，
   第二组被换成 `wuthering` 之类乱词。

修复（重写该函数）：

- 分组扫描改用 `_PRESET_GROUP_RE`（支持转义括号）；
- 每个角色 LoRA 取**权威首激活词**（触发词字段第一个有效 token），按分组顺序一对一替换；
- 「已点名」守卫改为：每个权威激活词（**归一化核心**）都已出现在某分组内才跳过——
  否则即便 prompt 已含 `blue hair` 等无关 token 也照样对齐；
- **标识符判定改用「取转义括号前的引导词」**（`re.split(r"\s*\\?\(", _s, 1)[0]`）：
  旧写法 `" " in _s` 会误杀 `qingxiao \(wuthering waves\)` 这种「名 (作品)」形态（含空格），
  导致落到 `sword` 上被错换；现在 `qingxiao` / `Denia` 正确识别为标识，短语
  `blue sky` 仍被跳过；
- 仅当组内标识与权威词**不一致**才替换（已对上、含下划线/空格变体核心相认的——如
  `Denia\(wuthering_waves\)` ↔ 达妮娅——不改动）。

测试：`tests/test_prompt_guard.py` 新增 37（用户原样提示词 → qingxiaowuwa 换成清宵
权威激活词、达妮娅组不动；已写对不改动；单分组不处理），全套 38 项通过。

## v7.7.84（已进分组的激活词不再裸露在公共区：去重 + 注入定位认下划线变体）

用户实测（2026-10-15）：`2girls, qingxiaowuwa, Denia\(wuthering_waves\), side_by_side,
…, (qingxiaowuwa:1.2), (Denia\(wuthering_waves\):1.2)`——LLM 把激活词既写进了分组、
又在公共区裸露复述一遍。这不是预设问题，是**去重缺失**：没有任何一步把「已在分组里」
的激活词从公共区拿掉。

修复：

1. 新增模块级 `_dedupe_char_tags_from_common`：每个权重分组的**首个 token**（按
   惯例是激活词）算「已归位」，公共区里归一化核心与之相同的裸露词剥掉。分词时
   权重分组整体算一个 token（内部逗号不拆）；分隔符统一重建为 ", "，不断链。
   匹配走 `_norm_tag_core`（去空格/下划线/反斜杠/括号再比）——LLM 手写的
   `Denia\(wuthering_waves\)` 与分组里的同形词天然相认。只剥「分组内已有」的：
   场景/质量词（side_by_side、night…）与分组里没有的词一律保留（身份不能丢）。
2. `_inject_tags_into_char_group` 定位改用归一化核心——LLM 手写下划线形态
   `Denia\(wuthering_waves\)`、库里是 `denia \(wuthering waves\)`，旧式子串匹配
   因空格/下划线差异失配，装扮永远注不进去（v7.7.83 用户实测装扮没进组）。
3. 接线：`_do_draw` 多人块在混合式改写之后执行去重，剥除项打日志
   `【多人分组】 公共区裸露的角色激活词已剥（分组内已有）: […]`。

测试：`tests/test_prompt_guard.py` 新增 36（用户原样提示词逐项断言：裸露剥除、
分组保留、逗号不断链、场景词不动、归一化跨写法相认、无分组原样），35 补下划线
定位用例。全套 36 项通过。

## v7.7.83（装扮预设路由进角色分组——「角色相关内容不裸露在公共区」正式定为规则）

用户定则（2026-10-14）：**角色相关的内容（触发词、装扮预设）必须写进对应角色的
分组括号，不许裸露在公共区**。v7.7.82 的「多人时跳过默认装扮预设」处理错了方向——
预设里的装扮词应该**注入到该角色的分组内**，而不是丢弃；另外画风 LoRA 的触发词
（`@NJSW33T` 等画师/风格 tag）全局追加是**合法用法**，不删、不拦截。

实现：

1. 新增模块级 `_inject_tags_into_char_group`：在正向提示词里找到**包含该角色
   激活词的权重分组**，把装扮词注入组内（保持原权重）。分组 body 允许含转义括号
   （`\(wuthering waves\)` 是 Danbooru 角色 tag 标准形态）——旧式 `[^()]*` 正则
   遇到会断（log5.log 里「2 个分组被数成 1 个」的根源之一），新正则
   `\(((?:\\.|[^()])*?):权重\)` 修复；
2. `_apply_lora_presets(presets, positive, negative, multi_context=False)`：
   - `multi_context=True`（多人画面 / ≥2 角色 LoRA 同开）时，**角色 LoRA** 的预设
     内容以触发词字段的第一个激活词定位自己的分组、注入组内；找不到分组 →
     **跳过并告警**（宁缺勿污染，提示让 LLM 写分组括号）；
   - 画风/工具类 LoRA 预设不受影响，照旧全局追加；
   - 单角色画面（multi_context=False）照旧全局追加（只有一个角色，不存在罩人问题）；
   - 预设内容过净化器（v7.7.82）保持：`1girl/solo/masterpiece` 任何场景都进不来；
3. 两个调用点（显式点名预设 / 默认装扮预设）都传多人语境；v7.7.82 的「跳过默认
   预设」闸门移除，统一走路由逻辑。

测试：`tests/test_prompt_guard.py` 新增 35（转义括号分组可定位、注入组内不动别的
角色、无分组时跳过、画风预设仍全局、单人照旧），全套 35 项通过。

## v7.7.82（来源追踪立功：默认装扮预设绕过全部防线是本轮污染源；锚点抽 HTML 出垃圾）

log5.log（v7.7.81 运行）逐行核对，三个问题全部实锤：

1. **本轮真正的污染源是「默认装扮预设」**：`【LoRA】应用预设：清宵-默认（追加正向=
   qingxiao \(wuthering waves\), 1girl, solo, full body, blue hair, …, white high heels）`
   ——「清宵」的默认预设里存了整段 C 站推荐串，预设路径（v5.10.53 装扮语义）在
   触发词拦截 / 净化器 / 多人计数清理**三道防线之前**执行且全部绕过，整段进了
   2girls 公共区。触发词追加路径只贡献了 3 个 @ 残渣。
2. **@ 垃圾词供体点名成功**（v7.7.81 的来源日志立功）：
   `@NJSW33T←LoRA「NIJI甜点」, @4x0style←LoRA「鬼猫风格」, B4d4n4t0my←LoRA「细节处理器」`
   ——三个画风/工具 LoRA 的触发词字段里各混了一个垃圾词（这三个字段请手动清一下）。
3. **达妮娅的描述是 C 站复制的富文本 HTML** → `identity_anchor_tags` 把整段
   `<p>/<span>` 当成一个「标签」做维度匹配，抽出几百字符的垃圾锚点
   （`</span></p><p>…暂定的最终版…`）→ 混合式改写因「缺锚点」放弃。

修复：

1. **默认预设双重防线**：
   - 角色 LoRA（分类=角色 或 触发词带人数标签）在**多人画面 / ≥2 角色同开**时
     **跳过默认装扮预设**（装扮=自带形象的复述，全局追加必然罩到别人身上；
     要换装请显式点名预设或让 LLM 写进角色分组）——与触发词拦截同一口径；
   - `_apply_lora_presets` 对所有预设内容过 `sanitize_trigger_words`：
     计数/质量词剥除、装扮词保留（单角色场景套默认预设时 `1girl, solo` 也不再漏进）。
2. **锚点抽取剥 HTML + 长度兜底**（`prompt_guard.identity_anchor_tags`）：输入含
   `<` 时先剥标签、`html.unescape`、压空白；超过 80 字符的「标签」直接跳过
   （真实 Danbooru tag 没这么长）。达妮娅的锚点此后是干净的
   `white dress / jewelry choker / …`。
3. v7.7.81 的锚点链验证通过：`【身份锚点】 用 LoRA 描述为「qingxiao \(wuthering waves\)」
   #lora_d73a3024 提供锚点: ['blue hair', 'blue eyes', …]`——按首个激活词查询、
   描述兜底，链路已按设计工作。

测试：`tests/test_prompt_guard.py` 新增 33（HTML 描述锚点）、34（预设内容净化），
全套 34 项通过。

## v7.7.81（别名查库改默认关 + 「原话点名」角色 LoRA 对形象剥除不可见——第三处接线洞）

用户两连问（2026-10-14，附 log3.log）：「我都关闭了 LoRA 的别名查询，为啥还是会触发」+
「提示词还是没搞对，描述内容还是跑到公共区」。日志行号比对确认用户跑的已是 v7.7.80——
形象剥除**依然**没生效。

**问题一：别名**。日志刷 `别名「Girl」/「deepseek」/「Wuthering」/「Waves」与现有键冲突`
——`_lora_library` 把每条 LoRA 的**「关键字」字段拆词后无条件混进别名索引**
（`aliases = [name] + keywords_list`），`lora_keyword_auto` 关掉只挡「原话关键字自动启用」，
挡不住关键字进索引、被查中、刷冲突日志（`Wuthering`/`Waves` 就是「心月狐3」的关键字占了键）。

修复：新增配置 **`lora_alias_lookup`（默认关）**——别名索引只在此开关开启时才收
「关键字」键；关闭时查库（`/draw --名称`、LLM loras 参数、临时补全、模糊匹配）只按
**名称**（精确 + 版本后缀归一的唯一模糊）。关键字的另两个用途不受影响：
原话自动启用（`lora_keyword_auto`）、LLM 区分引用（列表展示）。
WebUI 分区表（GROUP_META）同步收进「LoRA 列表」组。

**问题二（本轮真正的洞）**：用户说「画清宵和达妮娅」→ `_match_loras_by_raw_message`
按名称命中 → **临时从全局库补全**启用（摘要里 `清宵:1.0` 没有 `#lora_id` 正是证据：
临时补全条目不带 ID）。而形象剥除/触发词对齐/身份锚点/混合式改写的共同入口
`_char_lora_triggers` 只看 **lora_map（LLM 参数）∪ 工作流 loras 配置**——
「原话点名 → 临时补全」这条来源对它不可见 → 拿到空列表 → **整条链路静默空转**
（全部早退、无日志，所以 log3.log 里连一行「LoRA 形象」都找不到）。v7.7.76/79/80
接连修的都是「名字对不上」的变种，这一处是「启用来源没算全」。

修复：

1. `_char_lora_triggers(lora_map, wf, event=None)`：传 event 时把
   `_match_loras_by_raw_message(event, include_keywords=False)`（只按名称）命中的
   LoRA 并入候选；三个下游（形象剥除、触发词对齐、`_apply_multi_identity` 锚点链）
   全部把 event 传到底。
2. 锚点查询改为**每个角色 LoRA 只取触发词字段的第一个有效激活词**（净化后首个
   token）——整段推荐串里的外观/服装/人数 token 拿去查 Danbooru 只会产出
   「blue hair」这类垃圾角色块；v2「LoRA 描述」档直接用 v1 携带的库条目
   （激活词按 token 反查库名本来就查不中），角色判定同步放宽到 `looks_char_lora`。
3. 触发词追加日志带**供体**：`已追加到正向提示词: [...]（来源: @NJSW33T←LoRA「xxx」）`
   ——本次日志里 `@NJSW33T/@4x0style/B4d4n4t0my` 不是清宵供的（清宵已被拦截），
   是某个画风/工具类 LoRA 的触发词字段里被填了这三个词，升级后日志直接点名，
   把那个字段清掉即可。

测试：`tests/test_prompt_guard.py` 31 扩展（原话点名来源、不传 event 零开销）、
新增 32（别名开关：默认索引只收名称键，开启后关键字可定位），全套 32 项通过。

## v7.7.80（形象剥除全程没生效：`_char_lora_triggers` 两个接线洞——category 缺失 + 库名不一致落空）

问题（用户 2026-10-14，连续第三轮）：LLM 从 LoRA 描述参考来的内容（外观/服装）被写进
**公共区**而不是对应角色的分组括号里，两个人被同一套装备罩住。SKILL.md 第 234 条明明
早已禁止「把角色专属标签写到分组外」，且 v7.7.69 就做了代码兜底
（`_strip_lora_echo_appearance`：用户没说改外形/换装时自动剥除复述的标签）——
为什么兜底全程没跑？

根因（对照源码实锤，与 v7.7.79 同类病、另一条接线）：
形象剥除的入口 `_char_lora_triggers`（判定「本次有哪些角色 LoRA」）有两个洞：

1. **`_loras_of` 合并条目不带 `category` 字段**：合并条目是 `loras_text` 有限信息
   ∪ 库字段拼的，拼的时候漏了 `category` → `_le.get("category")` 永远拿不到
   「角色」→ **工作流默认启用/常驻的角色 LoRA 全被过滤**，剥除直接空转；
2. **lora_map 名字用 `_lib_idx.get(名)` 精确查**：LLM 传的工作流名（如「清宵」）
   与全局库名（`qingxiaowuwa`）不一致、靠模糊匹配才命中时落空 → 条目被当
   None 丢弃。v7.7.76/79 修了收集与拦截两处的同类问题，唯独这条接线漏网。

修复：

1. `_loras_of`（含 lib-miss 分支）与 `_do_draw` 临时补全条目统一补上
   `category` 字段；
2. `_char_lora_triggers`：lora_map 名改走 `_lora_lookup`（精确/别名 → 唯一模糊），
   与 `_loras_of` 同源；角色判定放宽到 `looks_char_lora`（触发词自带人数标签的
   也按角色对待），与 `_char_lora_skip_plan` 口径对齐；
3. 影响面：`_align_character_lora_triggers`（触发词对齐）、`_resolve_identity_anchors`
   （权威锚点/混合式改写）、`_strip_lora_echo_appearance`（形象剥除）三个下游
   全部受益——名字不一致的场景下它们此前全部静默失效。

修复后的多人链路（设计如此，此前从未真正走通）：LLM 抄进公共区的描述内容 →
用户没说改外形/换装 → `【LoRA 形象】` 剥除复述标签 → 插件按「角色卡锚点 →
LoRA 描述 → Danbooru 校正」补权威身份锚点进各分组 → 公共区只剩人数/关系/场景/镜头。

测试：`tests/test_prompt_guard.py` 新增 31（`_char_lora_triggers` 接线：库名不一致
模糊命中、合并条目 category、画风不混入、触发词带人数按角色对待），全套 31 项通过。

## v7.7.79（角色拦截判定漏了「工作流名 ≠ 库名」：模糊命中的角色 LoRA 触发词照旧全局追加）

问题（用户 2026-10-14 复测 v7.7.78）：`2girls` 双人图里「清宵」的整段角色外观标签
（`qingxiao \(wuthering waves\), full body, blue hair, …, @NJSW33T, B4d4n4t0my`）
**仍然**被追加进公共提示词——但 `1girl, solo` 与 `masterpiece` 等已经消失。

现象解读（这不是 LLM 乱写，是插件的判定漏了一条路）：
计数标签消失 = v7.7.78 的 `sanitize_trigger_words` 在收集路径生效了；
外观标签还在 = 同一版加的「角色 LoRA 触发词不全局追加」**没触发**。

根因（对照源码实锤）：角色判定写的是 `_lib.get(enabled名)` **精确键**查全局库，
而 `enabled` 里的名字来自工作流 `loras_text`（如「清宵」），全局库条目名却是
`qingxiaowuwa` 这类——两者靠 `_lora_lookup` **模糊匹配**才命中。精确键落空后
`category`、`trigger_words` 全查到空 → `looks_char_lora("")=False` → 不进拦截集合；
而收集路径走的是 `_loras_of` 合并条目（里面带着模糊命中的库字段 `trigger_words`），
于是「判定查空、收集照拿」，整段触发词照旧全局追加。v7.7.78 的判定与收集**不同源**，
这是结构性漏洞，换任何名字都能复现。

修复：

1. **判定抽成模块级纯函数 `_char_lora_skip_plan`**：触发词来源与收集路径**同源**
   （`loras_cfg` 合并条目优先，再退 `_lora_lookup` 规范条目、最后才退库索引精确键）；
   判定条件不变（分类=角色 或 触发词带人数标签），拦截条件不变（≥2 个角色 LoRA
   同开，或画面多人时哪怕 1 个也拦）。
2. **判定依据日志**：拦截触发时打 `判定依据: 清宵(分类=无/触发词带人数)`；
   未拦截时也打一行角色判定结果——下次再出污染，日志直接给出「为什么没拦」。
3. `tests/test_prompt_guard.py` 新增 30：复刻「工作流名清宵 / 库名 qingxiaowuwa、
   仅模糊命中」事故场景断言拦截生效；另覆盖分类=角色、纯画风、库内查不到但
   工作流条目自带人数标签等 6 种输入。全套 30 项通过。

## v7.7.78（角色 LoRA 触发词污染公共提示词：计数标签源头剔除 + 多人画面不全局追加）

问题（用户 2026-10-14 实测）：出一张 `2girls` 双人图，公共提示词尾部被追加了一整段
`qingxiao \(wuthering waves\), 1girl, solo, full body, blue hair, …, @NJSW33T, B4d4n4t0my`——
「清宵」LoRA 的 `trigger_words` 字段被整段填入了 Civitai 推荐提示词，插件逐词追加进公共区：

1. `1girl, solo` 与画面实际的 `2girls` **直接打架**（人数语义冲突，可能少画一个人）；
2. 整段角色外观标签（发型/服饰/丝袜/高跟鞋…）污染公共提示词，两位角色都会被罩上「清宵」的外形；
3. 推荐串里的质量词/负向词残渣（`masterpiece`、`B4d4n4t0my` 即 leet 写法的 bad anatomy）纯属噪音。

根因：① 触发词追加路径对 `trigger_words` 字段逐词照搬，没有任何净化；
② v5.14.0 的「角色 LoRA 触发词不全局追加」只在 **≥2 个分类=角色的 LoRA 同开**时生效——
本例另一位角色 LoRA 分类没标「角色」，于是「清宵」的整段标签走了全局追加；
③ 追加发生在多人计数清理（v7.7.70）**之后**，追加进来的 `1girl, solo` 不会再被清到。

修复（三层防线）：

1. **源头净化**（`prompt_guard.sanitize_trigger_words`，新增）：触发词拆词后剔除两类标签——
   计数标签（`1girl` / `2girls` / `solo` / `solo_focus` / `two girls` 等中英写法）与
   质量/负向 meta 残渣（`masterpiece` / `best quality` / `bad anatomy` / `watermark` 等）。
   人数由改写 LLM 根据画面统一决定，触发词永远不该携带计数。用户填写的激活词本身
   （哪怕再长）永不改动；`@xxx` **保留**——`@` 是 Anima 画师名的合法前缀，不能误杀。
   自动列表与 LLM 增补两条路径都走净化，剔除项打日志。
2. **角色判定放宽 + 多人画面拦截**（`prompt_guard.looks_char_lora`，新增 + main.py）：
   分类没写「角色」但触发词自带人数标签（整段抄推荐串的典型特征）的也按角色 LoRA 对待；
   且只要画面本身是多人（`is_multi_person(positive)` 命中 `2girls` 等），**单个**角色 LoRA
   的触发词同样不全局追加（应由 LLM 写进各自的角色分组括号——本例里 LLM 其实已写对了
   `(qingxiao \(wuthering waves\), high collar, gold trim, sword:1.2)` 分组）。
   顺带：单条触发词 ≥8 项时告警「疑似整段推荐提示词，建议只保留激活词（1~3 个）」。
3. **追加后复检兜底**（main.py）：触发词追加完重跑一次 `clean_multi_count_conflicts`，
   确保最终进工作流的提示词里没有与人数打架的单人计数（漏网的含计数自然语言句也在此拦下）。
4. **改写 LLM 约束**（`_lora_ref_tail`）：喂给整理 LLM 的 LoRA 参考文本追加一条——
   描述里的整段推荐标签串**不要照抄**，人数/多人编排由 LLM 统一决定，质量词不许写，
   只提取与角色身份强相关的少数关键特征写进对应分组。

测试：`tests/test_prompt_guard.py` 新增 28（触发词净化：真实事故样本逐词断言）与
29（角色 LoRA 启发式判定），全套 29 项通过。

## v7.7.77（LoRA 与工作流都加稳定 ID：新旧数据自动补，日志/摘要可定位）

需求（用户 2026-10-14）：「为啥不用 ID 啊，绘图命中 LoRA 之后获取到 ID，触发词/描述通过 ID 查详情」
+「工作流也应该加 ID，新旧工作流都要」。此前 LoRA 库与工作流都以**名称**为唯一键，导致
① 同系列近名（清宵/清宵2）模糊匹配张冠李戴；② 改名后工作流 `loras_text`、日志、摘要里的引用全部失配。

实现：

1. **schema 加字段**（`_conf_schema.json`）：`loras` 模板加 `lora_id`、`workflows` 模板加
   `workflow_id`（`type: string`，默认空）。两者都是 `template_list`，WebUI 会自动渲染出输入框。
2. **新旧数据自动补 ID**（`main._ensure_stable_ids`）：读取时若条目没有 ID 就生成
   `lora_xxxxxxxx` / `wf_xxxxxxxx`（`secrets.token_hex(4)`，冲突重试）并**写回配置**
   （`self.config[key] = ...` + `save_config()`，AstrBotConfig 继承 dict）；已有 ID 原样保留；
   **只有真的补了才写盘**，正常路径零 IO。首次启动会打
   `【配置迁移】 LoRA 库有 N 条缺少稳定 ID，已自动补齐并写回配置`。
   `_lora_library()` 与 `_workflows()` 全部改走该方法——所以旧版本升级上来的数据也会补齐。
3. **ID 是行内字段、不是行号**：AstrBot 的 `template_list` 删一行会重排行号（`__template_key`），
   所以绝不能用行号当 ID；ID 存在行数据里，改名/改别名/删别行都不变。
4. **命中后按 ID 引用**：`_loras_of` 组装出的每个生效 LoRA 都带 `lora_id`；`_lora_lookup` 命中后
   日志/锚点/参考文本都带 `#lora_id`。
5. **日志与摘要带 ID**（排查"用错哪条"一眼定位）：
   - `【LoRA】 启用 清宵#lora_1a2b3c4d → qingxiao.safetensors`
   - `【绘图·摘要】 工作流 : 动漫#wf_9f8e7d6c` / `启用LoRA : 清宵#lora_1a2b3c4d:1.0, 心月狐#lora_…:1.0`
   - `【身份锚点】 用 LoRA 描述为「xinyuehu」#lora_… 提供锚点: [...]`
   - 喂给整理 LLM 的参考文本同样带 `#lora_id`
6. **近名歧义源头告警**（`_check_lora_name_collisions`）：同底模下两条 LoRA 名称互为近名
   （`_lora_name_matches` 判据，含版本后缀归一）时打一次警告，点名「清宵 ↔ 清宵2」这种配对，
   并说明插件已按唯一模糊匹配处理、建议改名或写全称。每个进程只报一次，不刷屏。
7. **WebUI 无需改动**：两个新字段会由 schema 自动渲染（LoRA 库页 / 工作流编辑弹窗），
   描述里写明"自动生成、请勿手动修改"。

验证：`tests/test_prompt_guard.py` 26 组 → **27 组**，新增第 27 组用 AST 从 main.py 原样抠出
`_ensure_stable_ids` / `_new_stable_id`，断言：① 旧数据补 ID、已有 ID 不动、LoRA 与工作流都补
② 补了必须写盘、无需补齐不写盘 ③ 批量生成 200 个 ID 互不冲突。全通过；
`compileall main.py` 零错；`_conf_schema.json` JSON 解析通过（两字段均已就位）；
产物 `dist/astrbot_plugin_comfyui_anima_v7.7.77.zip`。

> 说明：ID 让"命中之后"的引用、日志、摘要都唯一可追，但**入口匹配仍按名称**——LLM 与指令
> 物理上只能传名称（它们不知道库里的 ID）。所以 v7.7.76 的"唯一模糊 + 名字键优先"依然有效，
> 两版合起来才是完整方案。

## v7.7.76（LoRA 名称串了：画的是「清宵」，触发词/描述却拿「清宵2」的）

现象（用户 2026-10-14 实测）：出图用的 LoRA 是「清宵」，但提示词里的触发词、以及让它读的 LoRA
描述，全都是「清宵2」的——同系列两个 LoRA 张冠李戴。

根因（两处，都会把「清宵」配到「清宵2」）：

1. **模糊匹配不查唯一性**（主因）。`_lora_name_matches(config_name, cmd_key)` 有一条规则是
   "去掉末尾版本后缀后相等"（为兼容「安魂曲」↔「安魂曲1」而加）。于是拿「清宵」去库里找时，
   「清宵2」**也会命中**；而 `_loras_of` / `llm_draw` 的角色 LoRA 判定 / 指令 `--lora` 补全 /
   预设触发词收集等处都是 `lib.get(name) or next(... _lora_name_matches ...)`——取到第一个候选就用，
   不校验是否唯一。`_loras_of` 直接把命中条目的 `model_name` / `trigger_words` / `description`
   全部组装进本次生效 LoRA → 触发词与描述整体换成清宵2 的。
2. **索引键可能被别名抢占**。`_lora_lib_index` 把 name 与别名混在一个循环里 `setdefault`：
   若「清宵2」排在「清宵」前面、且它的别名里写了「清宵」，`idx["清宵"]` 就先被清宵2 占住，
   之后遍历到「清宵」时 `setdefault` 不覆盖 → 查「清宵」永远拿到清宵2。

修复：

1. 新增 `main._lora_lookup(name)`：**统一查库入口**，顺序 = 精确名/小写 → 别名精确 →
   **唯一**模糊匹配。模糊命中只有在全库只有一个候选时才采用；**多个候选（名称歧义）宁可放弃**
   （调用方按"库里没有"处理并告警），日志明确提示"请用完整名称或在别名里写清楚以消除歧义"。
   猜错的代价（张冠李戴）比查不到更大——这是本版的判据。
2. `_lora_lib_index` 改为**两轮遍历：名称键优先，别名键随后**（`setdefault` 语义），
   名字键绝不被别名抢占；别名与已有键冲突时打日志说明保留先注册者。
3. 五处调用点全部切到 `_lora_lookup`：`_loras_of`（工作流 LoRA 解析）、`llm_draw` 的
   角色 LoRA 分类/触发词判定、`_do_draw` 的 `--名称` 补全、`_do_draw` 的预设/旧式常驻触发词收集，
   以及（保留原有 `_match_loras_by_raw_message` 的"最长优先"消歧不动）。
4. 日志可观测性：模糊命中打 `【LoRA】 「清宵」模糊命中「清宵2」`；歧义放弃打
   `【LoRA】 名称「清宵」在库中有多个模糊匹配（['清宵2','清宵']），已放弃模糊匹配`。

验证：新增第 26 组测试，用**真实歧义场景**（库里「清宵2」排在「清宵」前面）断言：① 索引里
「清宵」键指向清宵自己 ② 查「清宵」拿到清宵的 `trigger_words`/`description` ③ 查「清宵2」
拿到清宵2 的 `model_name`。`tests/test_prompt_guard.py` 25 组 → **26 组**全过；
`compileall main.py` 零错；产物 `dist/astrbot_plugin_comfyui_anima_v7.7.76.zip`。

> 若你的库里确实有「清宵」和「清宵2」两条：本版之后，只要传完整名称就不会再串；
> 万一日志出现"多个模糊匹配"，把其中一条的别名写清楚（或改名）即可彻底消除歧义。

## v7.7.75（图都发出去了，别再念「我去找 XX LoRA」的查找过程）

现象（用户 2026-10-14 反馈）：图已经生成并发到群里了，bot 却还在收尾回复里自顾自地说
"我先去找一下 XX LoRA / 又看了工作流 / 确认了底模，然后才画的"——**图之后的步骤播报**，
用户看到的就是「图都出来了你还在念查找过程」，时序完全颠倒。

根因：此前只约束了两件事——① 不要复述**调用工具之前**说过的那句话；② 不要提 LoRA / 工作流 /
seed 等技术细节。但**没有禁止"描述自己刚才做了哪些操作步骤"**，于是模型把整个调用过程
（查 LoRA → 看工作流 → 确认底模 → 出图）当成"工作汇报"写进了收尾回复。

修复（`main.py` 工具返回值 ×2 + `skills/comfyui-draw/SKILL.md` + `comfyui_draw` docstring）：

1. `llm_draw` 与 `llm_img2img` 的成功返回文案新增一条硬约束（两条路径同步）：
   **不要在这句收尾里描述你刚才做了哪些操作步骤**（「我先查了一下 LoRA / 又看了工作流 /
   确认了底模，然后才画的」「我先去找 XX LoRA 的触发词…」），并说明原因——图此刻已经发到群里，
   这种步骤播报放图之后说就是时序颠倒；**真想播报步骤，请在调用本工具之前的那条消息里简短说一句**
   （如「我去看看有哪些 LoRA 可用～」），不要说第二遍。
2. `comfyui_draw` docstring 的收尾规则补同一条；SKILL.md「完整出图流程」第 7 步同步补
   "不要描述自己刚才做了哪些操作步骤 / 播报只在调用前说一句"。
3. 顺带在 SKILL.md 工具调用顺序说明里补一句：步骤播报只允许出现在调用 `comfyui_draw` **之前**。

验证：`compileall main.py prompt_guard.py` 零错；`tests/test_prompt_guard.py` 25 组全过（纯提示词
逻辑，本版改的是回传给模型的文案，不影响护栏）；产物
`dist/astrbot_plugin_comfyui_anima_v7.7.75.zip`。
（本机 `uv` 命令临时报「不受信任的装入点」，改用 uv 管理的解释器直跑：
`C:\Users\Noow\AppData\Roaming\uv\python\cpython-3.12.13-windows-x86_64-none\python.exe`。）

## v7.7.74（角色 LoRA 描述：整理提示词前只参考「本次要用到的」那几个）

需求（用户 2026-10-14）：「让 LLM 写提示词之前参考一下 LoRA 里面的描述，描述有点重要，
**不要把所有 LoRA 的描述都拿来参考了，只看需要用到的 LoRA**。」

这件事此前完全没做：LLM 写提示词时既拿不到 LoRA 描述（只能靠 `comfyui_loras` 自己查、经常不查），
插件自己的整理环节也一次都没把描述喂进去。于是模型只能凭记忆编外形——而 LoRA 库里用户自己写的
`描述` 往往就是角色设定本人（"红发双丸子头缀金铃、灰色渐变双马尾、红瞳、黑色无肩带连衣裙"），
比任何模型记忆都准。

修复：

1. `main._lora_reference_note(lora_map, wf)`：产出「本次要用的 LoRA 参考」文本块
   （编号 / 名称 / 类别 / 触发词 / 描述，单条描述截断 320 字、最多 8 条）。
   **只取本次生效的 LoRA**（`lora_map` ∪ `_loras_of(wf)`，即调用方要用的 + 工作流默认/预设启用的），
   **刻意不取整个 LoRA 库**——库里几十条描述全塞进上下文既挤占 token，又会把无关角色的特征带进
   画面（多人串味/同脸的常见来源之一）。库外临时启用的 LoRA（没有库条目）自动跳过。
2. 接入插件内部所有 LLM 整理/改写/扩写/翻译环节：`_translate_llm` / `_rewrite_to_anima_llm` /
   `_rewrite_to_real_llm` / `_rewrite_to_natural_llm` / `_rewrite_to_qwen_llm` /
   `_rewrite_to_char_sheet_llm` / `_enhance_prompt_llm` 统一新增 `lora_ref` 参数，由
   `_llm_refine_prompt` 与 `_boost_positive` 向下传递；参考资料以 `_lora_ref_tail()` 追加到提示词
   末尾，并附一条硬约束「以上是本次实际启用的 LoRA；未列出的角色/风格不要凭空写进提示词」。
   这条覆盖 `/画` 指令路径与第三方插件（伴侣插件等）调用路径——这两条路径的提示词是插件自己的 LLM
   改写的，之前完全看不到 LoRA 描述。
3. **身份锚点来源新增一档：LoRA 库描述**（`_resolve_identity_anchors_v2`）。顺序变为
   **角色卡锚点 → LoRA 描述 → Danbooru 校正 → 空**。这直接补上了上一版的缺口：v7.7.71 说
   "Danbooru 查不到就存角色卡"，而**原创角色（`suomingwuwa` / `xinyuehu` 这类）Danbooru 往往
   就是查不到的**——用户在 LoRA 库里写的描述本来就是最权威的设定，现在它成了第二优先锚点来源，
   不依赖网络。日志 `【身份锚点】 用 LoRA 描述为「xxx」提供锚点: [...]`。
4. 文档（`skills/comfyui-draw/SKILL.md` 新增「写提示词前先看本次要用的 LoRA 描述」节）：
   工具调用路径下要求**只用 `keyword` 查本次要用的那几个、不要把整个库的描述读进来**，并把查到的
   描述当作角色设定依据；若要画的角色有 LoRA 但没查到描述，就只写触发词、**不要凭记忆补外形**
   （写错的外形比不写有害，插件也会剥除与权威锚点冲突的复述）。

验证：`tests/test_prompt_guard.py` 24 组 → **25 组**，新增第 25 组断言「LoRA 描述里的中文外形
（红发/灰双马尾/黑裙）能被提取成身份锚点，且不会凭空产生描述里没有的兽耳」。全通过；
`compileall main.py prompt_guard.py` 零错；`test_llm_tool_docstrings.py` 8 工具 schema 全过；
产物 `dist/astrbot_plugin_comfyui_anima_v7.7.74.zip`。

用法建议（能显著减少"两个角色长得一样"）：把每个角色 LoRA 的「描述」字段认真写全
（发色/发型/瞳色/兽耳/标志性服饰/触发词），插件会自动把它当权威锚点用；描述写得越具体，
两人被拉开的幅度越大。

## v7.7.73（用户明说"各自有不同的体型服饰动作"却全写在括号外 → 公共区标签让两人共用）

现象（用户 2026-10-14 实测）：用户原话明确说了「她们**各自**有不同的体型、服饰和动作」，
但 LLM 产出的提示词里 `petite, tall, black dress, red dress, sitting, standing, blush`
**全在括号分组外面的公共区**。公共区的标签模型理解成**两人共有** → 两人穿同一套衣服、做同一个
动作、同一种体型 → 这正是"用户明明要求了不同、结果两人一模一样"的**直接原因**，也是此前几版
一直修不掉的根因之一（我一直在改"该怎么写"，没管"写到了哪儿"）。

参考实现的模板对此有硬规则（`_Refs/anima-master` 多人规划模板）：公共部分
（`common_tags`）只放人数 / 关系 / 场景 / 镜头 / 光影，**每个角色的 clothing / expression /
pose / props 必须在自己的语义块里**。我们此前的混合式渲染只把**组内**标签搬进人物块，组外的
一律当公共保留，于是 LLM 放错位置的内容原样留着、两人共用。

修复：

1. `prompt_guard.classify_common_tags()`：把顶层标签分成 `(公共, 角色专属)`。角色专属 = 命中
   外观维度（服饰 outfit / 体型 body / 兽化 animal / 发色 / 发型 / 瞳色）或动作·表情词表
   （`_PERSONAL_ACTION_TAGS`，刻意保守：`holding hands` / `looking_at_each_other` 这类**关系**
   词不进名单，两人共有才对）。判定保守——宁可漏判（维持现状）也不误判（把公共标签塞给某人）。
2. `prompt_guard.differentiation_intent()`：判定用户本轮是否明确要求差异化（各自 / 分别 /
   不同 / 不一样 / 各有 / 迥异 / 完全不同 / distinct / different / varied / various）。
   **只有用户确实要求差异化时**才做下面的归位——否则公共的动作/服饰两人共有是用户自己的选择，
   不该由插件替他改。
3. `build_hybrid_multi_person(..., assign_personal=True)`：把公共区里的角色专属标签按出现顺序
   **轮流归位**到各角色块（`petite, black dress, sitting` → A；`tall, red dress, standing, blush`
   → B），并在该角色的改写说明里记「+ 归位 [...]」。`main._apply_multi_identity` 按用户原话意图
   传入该开关。
4. **文档硬规则**（`comfyui_draw` docstring 多人规则 + `skills/comfyui-draw/SKILL.md` 避坑清单）：
   新增「最容易犯、也最致命的一条」——角色专属的体型/服饰/动作/表情**必须写进各自分组**，
   公共区只允许人数/关系/场景/镜头/光影/氛围，并给出正误对照；同时说明插件的轮流归位只是兜底、
   顺序可能与意图相反，所以还是请直接写进各自分组。

验证：`tests/test_prompt_guard.py` 21 组 → **24 组**，新增三组：① 公共/角色专属分类（含
`holding hands`、`looking_at_each_other` 不算专属的正向守卫）② 差异化意图判定（正反各 4 条）
③ 归位（断言四项专属标签不再出现在公共段、A/B 块各自拿到对应标签与动作、不启用归位时维持原状）。
全通过；`compileall` 零错；产物 `dist/astrbot_plugin_comfyui_anima_v7.7.73.zip`。

> 归位是**按出现顺序轮流**分配的，无法知道用户想给谁哪一件。它能把"两人共用"变成"两人不同"，
> 但不保证分配得符合本意——所以文档同时要求 LLM 直接写进各自分组。

## v7.7.72（术语更正：`anima-master` 是第三方插件，不是 Anima 官方仓库）

用户指出 `x:\_WorkSpace\Mine\_AstrbotPlugins\_Refs\anima-master` **不是官方**，而是另一个第三方
AstrBot 插件。v7.7.71 我把它的做法当"官方口径"写进了代码注释、`comfyui_draw` docstring、
`skills/comfyui-draw/SKILL.md`、CHANGELOG 与测试注释（共 179 处措辞），属于**事实性错误**——
会让后续维护者误以为那是 Anima 官方规范。本版把措辞全部改正，并对两类依据做明确区分：

- **模型层面的事实**（权威，来自模型发布方 circlestone-labs 的 ModelScope 模型卡）：
  Anima 基于 NVIDIA Cosmos-Predict2-2B-Text2Image 派生、文本编码器 Qwen 3 0.6B、VAE 为
  Qwen-Image VAE；Turbo 推荐 8~12 步 / CFG 1 / `euler`；提示词**标签与自然语言都支持、可混用**；
  **支持权重括号但官方建议"比 SDXL 用的更大"（示例 `(chibi:2)`）**；艺术家名**必须带 `@`**；
  角色名后建议补基础外貌；Turbo/Aesthetic 不建议 `score_*`。
- **该参考插件的方案选择**（不是官方规定，只是它实测可用的做法）：多人提示词用混合式
  （公共 tag + 每人一个自然语言块 `label: tag…`）、每人 3~6 个身份锚点、易混淆锚点加 `(tag:1.3)`、
  身份不一致时丢弃 LLM 的冲突外貌、"第一版不提供每角色独立 LoRA / 区域遮罩 / Regional
  Prompting"、那份多人负向词表。**我们照它实现了混合式渲染 + 锚点注入 + 该负向词表**，这些是
  合理且有测试背书的工程选择，但不能再标成"官方要求"。

改动范围：`main.py`（49 处）、`prompt_guard.py`（14）、`CHANGELOG.md`（97）、
`skills/comfyui-draw/SKILL.md`（12）、`tests/test_prompt_guard.py`（7）——统一把"官方"改为
"参考实现 / 参考插件 / 权威锚点"等准确表述，并在 v7.7.71 条目顶部加术语更正说明。
**功能逻辑一行未动**（`compileall` 零错、护栏 21 组全过）。

## v7.7.71（按 Anima 参考实现架构重做多人：剥除只做减法不够，必须补回权威身份锚点）

> ⚠️ **术语更正（v7.7.72 起生效）**：本节原先把 `x:\_WorkSpace\Mine\_AstrbotPlugins\_Refs\anima-master`
> 写成了「Anima 官方插件」，这是**错的**——它是**另一个第三方 AstrBot 插件**（用 Anima 模型做图的
> 社区实现），不是 Anima 官方仓库。下文「参考实现 / 参考插件」均指它；其中「混合式多人渲染 /
> identity_anchors / 不用角色 LoRA / 那份负向词表」是**该插件的方案选择**，
> 而**模型层面的事实**（Cosmos-Predict2-2B 派生、Qwen3-0.6B 文本编码器、Turbo 10 步 / CFG 1、
> 标签与自然语言混用、权重括号需比 SDXL 更大、艺术家名须带 `@`）出自 **Anima 模型发布方
> circlestone-labs 的模型卡**，那部分才是权威依据。

用户提供了 Anima 参考插件源码 `x:\_WorkSpace\Mine\_AstrbotPlugins\_Refs\anima-master`，本版据此
重做多人链路——**之前几版一直在错的维度上打转**（反复调提示词规则），根因是缺了参考那套
「权威身份锚点」机制，只做了减法。

### 参考源码给出的硬事实（本版的依据）

1. **多角色 LoRA 同开是参考不支持的场景**。`docs/prompting.md:57` 原文：「第一版不提供每角色
   独立 LoRA、区域遮罩或 Regional Prompting。**角色相似**、三人以上或肢体交叠复杂时仍可能需要
   多生成几个种子筛选。」全项目唯一的 LoRA 是加速用的 `anima-turbo-lora-v0.2`，**没有角色 LoRA
   的概念**。→ 用户「两人同脸」不是提示词写得不好，是模型层面的限制；此前我把这当成提示词
   问题反复修，是判断错了方向。
2. **参考身份一致性靠「角色名 + 权威标准 tag」，不靠 LoRA**。`docs/prompting.md:7`：LLM 给角色
   tag 候选 → 插件查 Danbooru character 分类校正 → Donmai 不可用回退 Safebooru；`:49`
   「已保存角色的固定 Tag 是外观身份的唯一依据」，冲突外貌直接丢弃；
   `anima/prompts/prompt_templates.py:170-172`：命中已保存角色时 **leave appearance empty and do
   not restate or alter their hair, eyes, species, ears, tail, body type…**（只规划可变服装/表情/
   姿势/道具）。→ 这解释了 v7.7.68「不剥外形」方向其实与参考一致，但**我们缺了"补权威 tag"这一
   步**，于是剥完两人只剩触发词，反而把同脸做实了（用户 v7.7.70 实测：`(suomingwuwa, standing:1.2)`,
   `(xinyuehu, standing:1.2)`）。
3. **参考多人提示词是「混合式」，不用 CLIP 权重括号绑定身份**。`anima/prompts/multi_person_prompt.py:386`
   的 `render_multi_person_character()` 返回自然语言块 `label: tag1, tag2, …`；`docs/prompting.md:53`
   「公共人数、场景、镜头和光影继续经过 Tag 清洗；每个人物的自然语言块、互动关系和空间关系
   **不会**送入 Tag 清洗器」；`tests/test_multi_person_prompt.py:273-294` 断言的最终形态即
   `2girls, duo, holding hands` + `green-eyed girl: …` + 自然语言互动句。
   权重只有两个内部值：`(tag:1.3)` 给易混淆身份锚点（`prompt_pipeline.py:672-677`）、
   `(key:2)` 给画风（`prompt_constraints.py:158-163`）——**参考从未文档化 1.2 这类通用权重**。
4. **参考多人负面词**（`multi_person_prompt.py:41-54`）：`twins, duplicate characters, cloned
   character, extra person, extra girl, extra boy, merged bodies, fused characters, character sheet,
   multiple views, split screen, comic panels`——直击同脸/多脸/分屏。
5. 参考模板**禁止**用左右描述画面区域、禁止 panel/split screen（`:168` "must never describe separate
   regions…Prefer one shared central group"）；互动里人物名统一改写为 `Character A/B/C/D`（`:229`）。

### 本版实现

1. **权威身份锚点**（新）：`prompt_guard.identity_anchor_tags()` 按维度优先级（发色→瞳色→发型→
   兽化→服装→体型，每维最多 2 个）从标签串里挑 3~6 个可见特征，跳过角色 tag 本身与人数词；
   `main._danbooru_identity_anchors()` 按触发词走插件已有的 Danbooru 客户端校正（进程内缓存 +
   4s 超时 + 异常降级）；`main._resolve_identity_anchors()` 的优先级 = **角色卡锚点 → Danbooru
   校正 → 空**，与参考「锚点是外观身份唯一依据」一致。角色卡那一档等价参考 `fixed_characters`，
   离线、最可靠。
2. **参考混合式渲染**（新）：`prompt_guard.build_hybrid_multi_person()` 把权重分组形态改写成
   `公共 tag + 每角色一个自然语言块`；`visual_label_for()` 按参考 `visual_label` 规则生成**唯一可见
   特征描述**（`red hair + fox ears → red-haired fox`），不含名字/序数/left/right
   （参考 `multi_person_prompt.py:221`）。**任一角色没有锚点就整体放弃重构、原样返回**——没锚点
   的角色块无法与他人区分，硬写等于造两个"空标签人"，比现状更糟。
3. **接入顺序**（关键）：`_do_draw` 里现在是「对齐触发词 → 剥除模型编造的外形 → **补权威锚点 +
   混合式渲染** → 清理与人数冲突的计数标签」。补在剥除之后，才不会出现"剥完没人补"。
4. **多人拦截器改为软告警**：原来"提示词没有 ≥2 个权重分组就拦截并要求重写"是 CLIP 时代的
   规则（参考并不要求），且会让模型白白重写一轮；现在只 `logger.info` 记录建议（`【多人提示】`），
   不再返回拦截文案。真正的兜底交给上面的自动混合式渲染。
5. **负向词并入参考词表**：`MULTI_FUSION_NEGATIVE` 头部加入参考 12 词（twins / duplicate
   characters / cloned character / extra person / fused characters / merged bodies / character sheet /
   multiple views / split screen / comic panels 等），通用畸形词（conjoined / two heads / fused
   fingers…）保留在后。
6. **文档**（`skills/comfyui-draw/SKILL.md` 多人章节 + `comfyui_draw` docstring）：删掉与参考冲突的
   "必须每角色一个权重分组、权重 1.1~1.3"，写明参考实现口径（多角色 LoRA 同开不支持 / 身份靠权威
   tag / 混合式 / 参考负向词 / 多种子筛选），并给出**可操作建议**：原创或冷门角色查不到 Danbooru
   时，把角色存进角色卡（`comfyui_character` / 角色指令）= 参考 `fixed_characters`，存一次永久生效。

### 没做的部分（如实说明）

- **参考那套"多种子候选 + 出图后视觉复检"没有实现**：`generation_verifier.py:372-389` 那种
  复检（人数/重复角色/分屏/身份串色/互动方向）需要多模态模型看图，成本与复杂度都高；本版只
  在文档里建议用户用 `prompts` 一次传 2~3 条自己挑，并且**没有**在用户没要求时擅自加张数
  （尊重既有"默认 1 张"的约定）。
- **不做"每个角色独立 LoRA"**（参考也不做），因此**多角色 LoRA 同开导致的脸部趋同无法根除**，
  只能靠权威锚点把差异拉大 + 多种子筛选。

### 验证

`tests/test_prompt_guard.py` 17 组 → **21 组**，新增 4 组，其中第 21 组直接复现用户 v7.7.70 的
事故现场（剥除后只剩 `(suomingwuwa, standing:1.2)` / `(xinyuehu, standing:1.2)`），断言补锚点后
两人的 visual_label **不同**（`red-haired fox` vs `white-haired`）且公共部分完整、权重括号消失；
另有锚点提取 / visual_label / 混合式渲染（含三种降级：缺锚点、组数不匹配、无分组）三组。
全通过；`compileall main.py prompt_guard.py` 零错；`test_llm_tool_docstrings.py` 8 工具全过。

## v7.7.70（用户贴回提示词发现三处不对：角色张冠李戴最致命 + 计数冲突 + 古装没被识别）

用户把实际出图的提示词贴了回来（`2girls, 1girl standing on the left and 1girl standing on
the right, (suomingwuwa, armor:1.2), (xinyuehu, hanfu:1.2), side by side, …`，LoRA 是
`锁暝:1.0, 心月狐:1.0`），三处不对，严重性递减：

1. **角色张冠李戴（最严重）**：分组里点名 `suomingwuwa` / `xinyuehu`（上一轮对话里的另两个人），
   而实际加载的角色 LoRA 是 `锁暝` / `心月狐`——**加载的是 A 的模型、点名的是 B**，出图根本不是
   那两个人。而且此时插件「多角色模式下不全局追加角色 LoRA 触发词」的分支也不生效（它按
   "提示词里有没有触发词"判断，此时提示词里有的是别人的触发词）。这比"多写几个标签"严重得多。
2. **与 `2girls` 打架的计数**：`1girl standing on the left and 1girl standing on the right` ——
   LLM 把左右站位写成一句自然语言，里面还各带一个 `1girl`。此前只清分组内的计数标签
   （`character.py` 归一时），裸的自然语言句清不掉；人数语义冲突下模型可能只画一个或画三个。
3. **衣服没被剥**：`armor` / `hanfu` 不在 outfit 词表里 → 识别不出是服装 → v7.7.69 的
   "服装复述剥除"漏掉了这两个（模型自己编的），两人各穿一套仍然趋同。

修复（`prompt_guard.py` + `main.py`）：

1. 新增 `main._align_character_lora_triggers()`：把分组里写错的角色标识**换成**本次真正启用的
   角色 LoRA 触发词。三重前提才动手——①启用了 category=角色 的 LoRA ②提示词里**一个**启用
   触发词都没出现 ③提示词里有 ≥2 个权重分组；组内找不到角色标识（只有衣服/动作）就跳过该组
   并说明。角色标识判定 = 组内**第一个**「单个英文词、不是服装配饰、不是通用场景/画质词」的
   标签（`suomingwuwa` ✓ / `armor` ✗ 因是服装 / `night` ✗ 因在 deny 集）。日志
   `【角色 LoRA 对齐】… 已按分组顺序替换角色标识: suomingwuwa → lockming…`。
2. 调用顺序改为 **先对齐、后剥除**（顺序不能反）：对齐后触发词才在提示词里出现，
   `_strip_lora_echo_appearance` 认得出"这些外形/服装是模型自己编的"，否则这一局的
   `armor` / `hanfu` 依然不会被剥。顺便把触发词收集抽成 `_char_lora_triggers()` 供两处共用。
3. 新增 `clean_multi_count_conflicts()`：多人提示词里与人数冲突的 `1girl` / `1boy` / `solo`
   一律剔除；**含这些词的自然语言标签整条剔除**（它们承载不了站位信息）。分组内也清，
   剥空的组整组删除。日志 `【多人计数】`。
4. `APPEARANCE_RULES.outfit` 补 `armor / hanfu / qipao / cheongsam / chinese clothes /
   chinese dress / wedding dress / evening gown / cloak / tunic / vest / jerkin / plate armor`
   （实测案例里的 `armor`、`hanfu` 此前都识别不出是服装，导致服装复述剥除与"共有服装"检测
   双双漏报）。

文档同步（SKILL.md 避坑清单 + `comfyui_draw` docstring 多人规则 1)）：多人提示词任何位置不得
再出现 `1girl/1boy/solo`（含写进自然语言句）；左右站位用 `side_by_side` / `from_side`；
标签系底模不读自然语言句子；传 `loras` 时 prompt 里的触发词必须是同一批角色。

验证：`tests/test_prompt_guard.py` 15 组 → **17 组**。新增第 16 组直接以用户这条提示词为样本
（`1girl standing on…` 整句剔除、分组内裸计数标签也清、单人场景不动）；第 17 组用 **AST 从
main.py 原样抠出** `_char_lora_triggers` / `_align_character_lora_triggers`（本机 import 不了
astrbot 运行时），覆盖替换成功、已点名则不动、只一个分组不动、无角色标识不动、无角色 LoRA 不动
五种分支。全通过；`compileall` 零错；docstring schema 8 工具全过。
（抠取时踩到一个细节：`main.py` 带 BOM，`read_text` 必须用 `utf-8-sig`，否则 ast.parse 报 U+FEFF。）

## v7.7.69（剥服装复述：撞脸的根没在「分组」，在两个角色编了同一套衣服）

现象（v7.7.68 上线后用户实测贴回出图提示词）：外形复述确实被剥干净了，
`2girls, (suomingwuwa, black strapless dress, detached sleeves, black coat on shoulders,
diamond choker, gold bells hair ornaments:1.2), (xinyuehu, black strapless dress, black choker,
detached sleeves, puffy sleeves, side slit, hair ornament, tassel:1.2), side_by_side,
looking_at_each_other, cowboy shot, …` ——**外形（red hair / fox ears / orange eyes）全没了，
但两个角色仍穿着同一套 `black strapless dress` + `detached sleeves`，于是两人照旧同脸。**

根因：v7.7.68 我给剥除范围划了一条「服装配饰一律不动」的线，理由是「换装是用户该干预的维度」。
这条线本身没错，错在**没区分服装是用户说的、还是 LLM 自己编的**——用户原话里根本没提任何服装，
`black strapless dress` / `diamond choker` / `tassel` 全是 LLM 为了"把角色钉在组里"自己发明
的（v7.7.68 才刚把那条错误规则删掉，但代码层的服装豁免没跟着改）。标签系底模眼里
「2girls + 同一套衣服」就是双胞胎，服装这个共有项一在，两人必然趋同——**服装才是撞脸的主因，
外形剥不剥只是次要因素**。

修复：

1. `strip_lora_echo_appearance(text, dims=…)` 增加维度参数：`LORA_ECHO_DIMS`（外形，默认）
   与 `LORA_ECHO_DIMS_WITH_OUTFIT`（外形 + 服装配饰）。
2. `_strip_lora_echo_appearance` 改为**外形 / 服装两维独立判定**（而不是上一版的一刀切）：
   - 用户本轮提到发型发色兽耳等外形，或有染/剪/换类动词 → 保留外形，不剥；
   - 用户本轮提到服饰名或穿/戴/脱/套类动作 → 保留服装，不剥；
   - 都没提 → 两维都剥，服装交给 LoRA 自带的 outfit。
   这样「只说画两个角色」得到 `(suomingwuwa:1.2), (xinyuehu:1.2)` 这样的干净分组，
   而「给她换成红裙」仍然只给该角色加衣服。
3. 新增 `outfit_intent()`：判定用户是否干预服装。中英连写场景有坑——`\b` 在
   Python 里对 CJK 字母也算 `\w`，所以"戴个choker"里"个"与"c"之间**没有词边界**，
   `appearance_dims` 的英文服饰正则会漏判；为此在用户原话这种短文本上额外做英文服饰词
   **子串**兜底（`_EN_OUTFIT_HINTS`）。
4. `APPEARANCE_RULES.outfit` 继续扩充（配饰是服装维度，实测案例里都在这）：
   `ornaments? / hair ornaments? / hairpins? / hair pins? / hairpieces? / tassels? /
   bells? / scrunchie / pendants?`（此前 `gold bells hair ornaments`、`tassel` 这类根本识别不出
   是配饰，导致"共有服装"检测漏报）。

文档同步（SKILL.md + `comfyui_draw` docstring + 多人拦截重写模板）：把"禁止自己给角色编衣服"
写进规则，并说明理由是"两人编同一套会被理解成双胞胎"；插件兜底描述改为"外形与服装各自独立
判定，说了才保留那一维"。

验证：`tests/test_prompt_guard.py` 13 组 → **15 组**，新增两组直接以用户这次的真实提示词为样本
（含服装维度剥除后 `black strapless dress` 计数归零、触发词/权重/场景全留；服装干预意图的
正反判定，含"戴个choker"这个 `\b` 失效的坑）。全通过；`compileall` 零错；
`test_llm_tool_docstrings.py` 8 工具全过；`test_logic.py` 1~4 组过。

## v7.7.68（角色 LoRA 已自带形象：剥掉提示词里对形象的复述 + 多人撞脸告警）

现象（用户 2026-10-14 实测）：只说「画两个角色」并加上她们的 LoRA，出图提示词却是
`masterpiece, ..., 2girls, (suomingwuwa, red hair, twin hair buns with gold bells, long
grey-tipped twintails, red eyes, black strapless dress ...:1.25), (xinyuehu, long white hair
with black tips, single hair bun, fox ears, orange eyes, ...:1.25)` ——**一大段外形标签全是
插件/文档逼 LLM 复述出来的**，用户明确表态：

> 「我只是说了画两个角色并加上她们的 LoRA，为什么要加这么多没必要的提示词？应该各自使用
> 她们的 LoRA 自带的画风啊，除非我说穿啥衣服、做啥动作才需要加。特别是形象，都加了 LoRA
> 为什么还要写头发颜色？」

附带症状：两人画出来一模一样（同脸 + 同套 `black strapless dress`）。

根因（三处口径都要改，其中一处是代码真空）：

1. **文档明确要求补外形**。`skills/comfyui-draw/SKILL.md` 多人第 2 节写着「每个角色的分组里
   还必须再写 2~4 个该角色最有辨识度的外观标签（发色/瞳色/兽耳/角等）与本图服装，把角色
   "钉"在组内」；`comfyui_draw` docstring 与**多人拦截返回给 LLM 的重写模板**里各有一份同样
   的要求（「每个角色分组里必须有：触发词 + 2~4 个外观标签 + 本图服装」）。这条是当年为治
   「两个角色 LoRA 同开 → 串味」加的对策，但与「LoRA 自带完整形象」直接冲突：它让模型用
   弱文本标签**稀释甚至覆盖**LoRA 训练进去的形象，凭记忆写还大概率写错。
2. **代码对角色 LoRA 路径零约束**。「别复述形象」的硬兜底只对**角色卡**存在
   （`_guard_appearance` → `strip_conflicting_appearance`）；角色 **LoRA** 路径此前任何检查
   都没有——触发词进了分组就算合格，外形词一路原样送到模型。
3. **「细节密度默认写丰富」没有人物维度豁免**。SKILL 要求标签系写 15~25 个标签、覆盖 6 个
   维度，却没有「命中角色 LoRA / 角色 tag 时跳过人物外形维度」的例外，于是多人时也把外形写满。

修复（`prompt_guard.py` + `main.py`）：

1. `strip_lora_echo_appearance()`：剥掉命中「角色自带形象」的外形标签（发色/发型/瞳色/兽化/体型），
   **括号权重分组逐标签剥**——组内角色 tag、用户明说的衣服、权重 `:1.25` 与场景标签全部保留，
   剥空了的组整组删除；**outfit（服装配饰）维度一律不动**。
2. `appearance_change_intent()`：用户本轮说了「染成 / 剪短 / 换成 / 加上猫耳 / change her hair…」
   之类改外形意图时**整体放弃剥除**（用户才是权威），这条与 v7.6.0 的换装过滤是同一思路。
3. `main.py` 新增 `_strip_lora_echo_appearance(positive, event, lora_map, wf)`，接入 `_do_draw`
   （多人负向兜底之后）。四重保守前提：本次确有 category=角色 的 LoRA 生效（`lora_map` ∪
   `_loras_of(wf)`）→ 其触发词出现在正向里 → 用户本轮无改外形意图 → 工作流未锁定提示词
   （`_fixed_prompt` 是用户自配配方，不动）。任一不满足即**什么都不剥**，异常也只记日志。
   日志：`【LoRA 形象】 剥除提示词里对其形象的复述 N 个: …`。
4. `multi_shared_appearance()` + `【多人撞脸】` 告警：多人且各角色分组**共用**同一批外形/服装
   标签时报警（实测形态：两组都写 `black strapless dress` + `detached sleeves` → 标签系底模
   理解成双胞胎 → 两人同脸）。**只告警不自动改**——换哪件衣服得听用户的。
5. `APPEARANCE_RULES.outfit` 补 `sleeves?`：`detached sleeves` / `puffy sleeves` 这类极常见的
   服装词此前识别不出 outfit 维度，导致「共有服装」检测漏报（连带扩写护栏也漏判）。

文档口径同步（SKILL.md + `comfyui_draw` docstring + 多人拦截的重写模板，三处原本互相冲突）：

- 多人第 2 节那条 ★★「必须再写 2~4 个外观标签 + 本图服装」**整条改写**为「角色 LoRA 自带完整
  形象（含原服装），分组里只写本图的变化项：触发词 + 用户明说的衣服/动作/表情」，并给出
  正误对照（对：`2girls, (suomingwuwa:1.25), (xinyuehu:1.25), holding hands, night`）。
- ★★ 的落点从「补外形钉住角色」改为「**差异化变化项**」：两人穿不同的衣服（最有效）、不同动作、
  不同道具；并写明「两人写同一套衣服 = 双胞胎 = 同脸」。
- 「细节密度」补人物维度豁免：命中角色 LoRA / 角色 tag 时外形整条跳过，标签数可以少于 15~25，
  **宁少勿凑**（凑数只会稀释 LoRA）。
- 多人拦截的返回文案同步改成「只放触发词 + 用户明说的衣服/动作」，避免拦截把 LLM 又引回
  补外形的老路。

验证：`tests/test_prompt_guard.py` 从 10 组扩到 **13 组**，新增三组全部以用户这次的**原始提示词**
为样本——① 复述剥除（外形全剥、触发词/衣服/权重/场景全留、剥空的组整组消失、服装维度不受影响）；
② 改外形意图判定（含"画两个角色并加上她们的 LoRA"这类**不得**误判成改外形）；③ 多人共有标签检测。
全通过；`compileall main.py prompt_guard.py` 零错；`test_llm_tool_docstrings.py` 8 个工具 schema
全通过；`test_logic.py` 1~4 组过。

## v7.7.67（多人贴在一起时的「连体人」兜底：负向畸形词 + 贴身构图风险告警）

现象（用户反馈，长期高频）：两人**贴在一起**（拥抱 / 贴脸 / 搭肩）出图时频繁出现
「一个角色长出两个头」「A 的身体长在 B 的身体上」这类融合畸形。用户明确说明
**要的就是两人贴近**，此前"让人站远一点"的思路方向错误，本版据此纠正。

根因（三条，都不是"模型不听话"）：

1. **负向侧对连体零约束**。`_do_draw` 的 negative 只有三个来源：LLM 传参、
   平台预设（`platform_store` 的 `negative_presets` **默认空列表**）、工作流
   `default_negative`。插件从不主动补词，于是 `conjoined` / `two heads` /
   `fused bodies` 这一串抑制词**一次都没进过图**。而负向只压畸形、**完全不影响两人
   靠多近**，是唯一"贴得近也能用"的杠杆——这条以前恰恰是空的。
2. **权重分组只做注意力加权、不做空间隔离**。`(charA:1.2), (charB:1.2)` 让 CLIP 更关注
   这两串特征，但像素上重叠的两人，其注意力区域也重叠 → 特征互串，下一步就是身体融合。
   这是结构性的：真要根治得靠区域控制（Regional Prompter / 蒙版分区域）或分开生成再合成，
   本插件当前没有这套能力（skill 里已如实标注）。
3. **贴身构图里最该避免的写法，文档此前反而在鼓励**。skill 与 `comfyui_draw` docstring
   让模型写 `hugging` / `holding_hands` / `leaning_on_each_other`（**没有具体部位**），
   并鼓励 `close-up` / `upper_body`；而"大头贴"把画面裁到腰线以上后，模型会省掉躯干连接，
   两人下半身直接叠成一块——这正是"身体长在另一个身上"的最主要来源。

修复（后端 `prompt_guard.py` 新增三段纯函数 + `main.py` 两处接入）：

1. `MULTI_FUSION_NEGATIVE`：18 个畸形抑制词（conjoined / fused bodies / two heads /
   extra torso / fused fingers / bad anatomy …）。**刻意不含任何人数词**——
   `solo` / `1girl` 放进负向会把 2 人压回 1 人，与多人目标相反，测试里有守卫断言。
2. `multi_person_hints()`：多人判定（英文计数标签 + 中文人数表述「两个女孩」「合照」等）
   + 两份风险清单——贴身易连体的**裁切词**（close-up / upper body / bust shot / 特写 / 胸像）
   与**笼统接触词**（hugging / holding hands / kissing / 拥抱 …）。带部位的写法
   （`cheek to cheek` / `head on shoulder` / `hugging from behind` / `shoulder to shoulder`）
   先从文本里剔除、不告警——它们是**推荐**形态。
3. `merge_multi_negative()`：负向**只增不覆盖**，按小写去重，用户原词与顺序一律不动；
   `custom` 参数可整表替换默认词表。
4. `main.py` 新增 `_boost_multi_fusion_negative(positive, negative)`（返回新负向 + info +
   warn），接入两处出图链路：`_do_draw_nai_style`（平台路径，负向默认值解析之后）与
   `_do_draw`（**LoRA 预设追加之后、注入之前**——此刻 positive 已是最终形态，多人判定最准，
   且补的负向不会被后续任何注入覆盖）。**不改写用户的正向提示词**：风险词只
   `logger.warning`，由日志/下轮改写去处理，用户的构图意图不动。
5. 顺手修一个隐蔽错位：`prompt_guard` **此前漏在 `main.py` 的 `importlib.reload` 热重载
   列表外**，热更新后跑的仍是旧护栏代码（既有的"前端新版、生图链路旧版"那类问题）。
   已补进列表——本次改的正是它的函数，漏了会表现为"功能没生效但不报错"。

文档（`skills/comfyui-draw/SKILL.md` + `comfyui_draw` docstring）：

- 互动标签改为**优先带部位**写法，并把 `hugging` / `holding_hands` / `leaning_on_each_other` /
  `kissing` 明确列为"别写"；新增「防连体」整节：禁贴身 `close-up`（改 `cowboy shot` /
  `full_body`）、必写畸形负向词（并说明插件已兜底、写了不重复）、负向绝不可含人数词、
  以及"为什么权重分组救不了贴一起"的原理说明。
- 删掉原第 3 节里"站远一点"式的暗示，明确写「**不要为了分开把构图改远**」。
- `comfyui_draw` docstring 底模语言规范里那句"互动用 `holding hands` / `hugging`"
  同步改为带部位写法（与新规则冲突，属同一处口径漂移）。

治不了的部分照实说清：区域控制（Regional Prompter / 蒙版）与"分开生成再合成"仍不支持，
多人 + 强贴身 + 多角色 LoRA 同时开时，畸形只能被压低、无法根除。

验证：`tests/test_prompt_guard.py` 从 7 组扩到 **10 组**（新增多人判定 / 风险词告警 /
负向并入三组，含"两个苹果"不误判、"四位数"不误判、人数词绝不入负向、全量词表零重复追加
等守卫），全部通过；`python -m compileall main.py prompt_guard.py` 零错；
`tests/test_llm_tool_docstrings.py` 8 个工具 schema 全通过；`tests/test_logic.py` 1~4 组通过
（第 5 组需完整 astrbot 运行时，本机环境限制，与本次改动无关）。

## v7.7.66（v7.7.65 的语种归一化为什么没生效：整理闸门是第二份判据）

现象（用户 2026-10-14 00:08 日志 `logs/log2.log`，已确认跑的就是 v7.7.65）：

- 底模 = `Qwen Image 2.1｜风格=qwen｜优先语种=中文`（日志 `main:6909`），AI 传的却是
  英文标签（`1girl, solo, anime style, …`），出图提示词**原样**就是那串英文标签；
- 决定性证据：整轮**没有任何 `【绘图·LLM*】` 日志**，且 `【耗时】 前序准备合计 0.0s
  （其中 LLM 整理 0.0s）` → LLM 整理那个 task **根本没被创建**。

根因（**判据写了两份，只改了一份**）：

- v7.7.41 在 `_do_draw` 里另写了一份调度判据 `_need_refine`，口径是
  「原生调用：可用 skill / 设定板 / **含中文**（Qwen 或必须英文）才进」——
  它比 `_llm_refine_prompt` 内部的条件更窄，是**先于**函数体的第二道门。
- v7.7.65 只改了 `_llm_refine_prompt` 内部（补了"优先语种=中文时英文输入也归一化"），
  闸门仍按旧口径判断：`原生 + Qwen + 英文标签` → `_zh_now=False` → 判据 False →
  **`asyncio.create_task(_llm_refine_prompt)` 都没执行**，函数里再正确也够不着。
- 这也是"改完之后用户说还是英文标签"的直接原因（用户实测反馈）。

修复（后端 `main.py`）：

1. **判据合并成一份**：新增 `_need_prompt_refine(wf, positive, source, has_input_image)`，
   把调度闸门的判据收进去；`_do_draw` 只调用它，`_llm_refine_prompt` 内部分支与其一一对应。
   删掉 `_do_draw` 里的手写判据（`_must_en_now` / `_zh_now` / `_plan_now` 系列）。
   两处判据一旦分开写必然再次漂移 —— 这是本次的教训，也是无法靠"再小心一点"避免的。
2. 新判据与 v7.7.65 的契约一致：
   - 显式关联 skill / 设定板意图 → 进；
   - 原生调用：Qwen（含中文 或 优先语种=中文）；必须英文（标签系）+ 含中文；
     优先语种=中文 + 提示词是英文写法；优先语种=英文 + 提示词是中文（自然语言系）；
   - 第三方调用：整理开关开着 → 进；关着 → 只在「必须英文 + 含中文」时进
     （那是关闭整理后唯一仍会执行的动作）；
   - 判据异常一律"进"（里面任何失败都只会保留原提示词，不会更糟）。
3. **Qwen 图像编辑不参与语种归一化**：编辑规范要求正文随指令语言，维持旧口径
   （只在输入含中文时进），避免多跑一次无意义的改写。

验证：

- `tests/test_prompt_lang_contract.py` 增至 13 组 + 10 项闸门断言：
  ★用户场景（Qwen 底模 + 优先语种=中文 + 英文标签 + 原生调用）**必须**判为需要整理，
  以及 Qwen 未配优先语种 / 自然语言系中文输入 / 标签系英文标签 / 优先语种未配 都**不得**
  空转；外加接线守卫（`_need_prompt_refine` 全仓只能出现 2 次 = 定义 + 调用、`_must_en_now`
  必须已删除）——防止再出现"两份判据";
- 全量自检 38 个 `tests/test_*.py` 除 `test_logic.py`（需完整 astrbot 运行时）外全过；
  `pyflakes` OK；`test_refine_fallback.py`（14 例 + 规范文档/设定板/skill）全过。

## v7.7.65（底模「优先语种」改成双向契约：配了中文就真的出中文）

现象（用户 2026-10-13 报）：

- 底模库里明明配了「自然语言 + 优先语种=中文」，出图提示词却仍是**英文 + 标签**
  （`1girl, silver hair, blue eyes, ...`），设置形同没有。

根因（`_llm_refine_prompt` 的语种处理**只有单向**）：

- 「必须英文」的底模（Danbooru 标签系 / Qwen 非中文优先语种）有中→英翻译兜底；
- 而「优先语种=中文」这一侧只有 **Qwen 家族**且**输入含中文**时才按中文规范改写
  （v7.7.54 引入），自然语言系（legacy 路径）**根本没接语种**，AI 自己写成英文标签时
  链路上没有任何一步会把它改回中文。
- 用真代码复现（AST 抠 `_llm_refine_prompt` + 假 self）实测：

  | 底模配置 | 输入 | 修复前 | 修复后 |
  | --- | --- | --- | --- |
  | Qwen + 优先语种=中文 | 英文标签 | **原样过去** | 按 Qwen 中文规范改写 |
  | Qwen + 优先语种=中文 | 中文 | 中文规范改写 | 中文规范改写（不变） |
  | 自然语言 + 优先语种=中文 | 英文标签 | **原样过去** | 按中文自然语言归一化 |
  | 自然语言 + 优先语种=中文 | 中文 | 原样 | 原样（不白跑 LLM） |
  | 自然语言 + 优先语种未配 | 英文标签 | 原样 | 原样（旧数据不动） |

修复（后端 `main.py`）：

1. `_prio_lang`（底模优先语种）**不再只在 Qwen 分支读取**，legacy 也用；新增契约判据
   `_want_cn` / `_want_en`（只认显式配置的「中文」/「英文」，未配一律不动）。
2. **新增反向归一化**（此前完全缺失）：
   - 优先语种=中文 且提示词是英文写法（`_looks_english`：无中文 + 含 ≥3 连续拉丁字母）
     → 按契约归一化。Qwen 家族走参考规范改写（`_lang=中文`）；其它走新增的
     `_rewrite_to_natural_llm`（措辞中立，只做语种/写法归一化，要求保留全部画面要素、
     不臆造、`<lora:>` 语法原样保留）。
   - 优先语种=英文 且提示词含中文（自然语言系）→ 同样按契约归一化为英文。
3. **Qwen 中文条件放宽**：`_qwen and (_want_cn or 含中文 or 显式关联 Qwen 规范)`——
   底模配了中文时，英文输入也走中文规范改写。
4. 明确排除，避免误伤：**标签系（`wf.is_anima`）**仍以英文标签为契约（优先级=中文对它
   只影响"中文输入要不要翻译"）；**Qwen 图像编辑**正文随指令语言，不强制中文；
   **优先语种未配**（旧数据）完全維持旧行为。
5. 新日志埋点 `【绘图·LLM⑥】 阶段=按底模语种归一化提示词`、`【语种归一化】 …`，
   便于一条 grep 看出"这次按底模契约改写了吗"。

边界与取舍：

- 归一化只在**语言/写法与底模契约不符**时触发一次（中文输入 + 中文契约不会白跑 LLM）。
- 改写失败（没配改写模型/超时）一律保留原提示词，绝不阻断出图（沿用既有约定）。
- 不去动"提示词丰富化（`_boost_positive`）"与标签系清理链，本次只补语种契约的缺口。

验证：

- 新增 `tests/test_prompt_lang_contract.py`：12 组断言，覆盖上表 5 种组合 + 标签系不得被
  中文化 + 标签系中文仍翻译 + 反向（优先语种=英文 + 中文输入）+ 第三方路径不变 +
  Qwen 编辑不强制中文 + 接线守卫（`_rewrite_to_natural_llm` / `_try_natural` / `_looks_english`），全过；
- 顺带修掉一个**既有失败**：`tests/test_refine_fallback.py` 第 ⑨ 例长期失败，根因不是产品代码，
  而是该测试的假 `_rewrite_to_qwen_llm` 签名停在 v7.7.54 之前（缺 `lang=`）→ 调用 TypeError
  被 `_try_qwen` 的 `except` 吞掉 → 静默回退翻译，看起来像"没走 Qwen 规范"。补齐签名后
  该文件 14 例 + 规范文档/设定板/skill 分支全过（产品侧 `_llm_refine_prompt` 无改动即可通过）；
- 全量自检（38 个 `tests/test_*.py`）除 `test_logic.py`（需完整 astrbot 运行时，环境限制）
  外全部通过；`pyflakes` 静态检查 OK。


## v7.7.64（引用图不再等于图生图：判定看意图，不再看"图能不能抠出来"）

需求（用户拍板）：

- 「很多时候本来就不该图生图，为什么动不动就被判成图生图？」——用户日常就是**回复（引用）
  某条消息**在聊天，而被回复的那条恰好带图，于是插件把它当成"用户要拿这张图做参考"。
- 用户原话：「引用图**也不一定**会图生图啊」。这话点出了根子：**旧判定挂在"图能不能抠出来"上，
  而不是挂在意图上**。

根因（v7.7.35 ~ v7.7.63 的遗留语义）：

- `_extract_images` 把「引用消息里的图（`Reply.chain` 内嵌 / AstrBot 引用解析 / 按需拉取）」
  与「本条消息自带的图」**不加区分**地塞进同一个 `event_images`，而 `strong_img2img =
  有 image 参数 or event_images 非空`。于是只要"引用里那张图这次能被抠出来"，就判图生图。
- 能不能抠出来取决于平台当次给不给（日志实证：`失败 [引用消息内嵌图片] / [引用消息API回退]
  无法解析为本地路径` 频繁出现），所以同一个"回复一张图 + 说句别的"的动作会**时而图生图、
  时而不图生图**——不可预测，这正是用户体感"乱判"的来源。
- 更糟的是 v7.7.59 的兜底②：引用图抠不出来时，用**会话缓存里最近 1 张用户图**顶上。它同时
  制造"文生图被整成图生图"和"参考图不是你给的那张"，收益极小、风险很大。

修复（后端 `main.py`，前端 `ConfigView.vue`，配置 `_conf_schema.json`）：

1. **取图拆分**：`_extract_images(event, split=True)` 返回 `(own, ref)` —— `own` = 本条消息
   自带的图（含卡片图，用户此刻真的发了图），`ref` = 引用来源的图。不传 `split` 时行为不变
   （仍是引用图优先的扁平列表，保持 v7.7.35 多图语义）。
2. **引用图闸门**：`ref` 只有满足下列之一才参与判定并当参考图，否则**整批丢弃**（不判、也不用）：
   - 用户原话命中 `_I2I_INTENT_RE`（这张/这幅/该图/图片里/参考/照着/仿照/基于这/继续改/再改/
     重新改/接着改/改一下…，纯本地、确定性，只认 `event.message_str` 用户原话，不用 LLM 生成的
     提示词——同 v7.0.17 的比例词口径）；
   - LLM 显式要图生图（传了 `img2img_workflow`）——工具说明本来就要求这样；
   - 配置 `img2img_from_quote=always`（保留旧行为）。
   刻意**不**收「改成/换成/变成/染成」这类泛化动词：它们在纯文生图提示词里太常见
   （「画一个变成人鱼的少女」「把头发改成粉色」），收了就会把正常文生图又拐回图生图。
3. **删掉会话缓存兜底②**：引用图取不到就是取不到，由调用方决定提示重发还是回退文生图，
   绝不拿一张别的旧图冒充参考图。（`/放大`、`/抠图` 本就有自己的 `_pick_recent_images` 兜底，
   不受影响；`/img2img` 指令也有自己的补图链。）
4. **新配置 `img2img_from_quote`**：`intent`（默认，推荐）/ `always`（旧行为）/ `never`
   （引用图永不参与，只认显式参考图或本条自带图）。只影响 `comfyui_draw` 的自动判定，
   AI 显式调用 `comfyui_img2img` 或显式传参考图不受影响。
5. **日志**：判定行改成打「本条自带图 N 张 / 引用来源图 M 张 + quote_mode + 引用意图 + LLM 是否
   指定 img2img_workflow」，并在弱信号回退后再打一行 `图生图判定（最终）`——旧日志里那行
   `is_img2img=True` 打在回退之前，会让人误以为"走了图生图"（排查时被误导过）。
6. 工具说明（`comfyui_draw` docstring）同步补充：「只是回复/引用了一条带图的消息、而自己没说
   要改那张图，不算图生图，不要传 img2img_workflow」——让模型少一次误传。

边界与取舍：

- 「本条消息自己发的图」仍是强信号（用户此刻确实给了图），本次不动。
- 意图词是**纯本地正则**，不依赖模型服从性；模型若同时传了 `img2img_workflow` 也算过闸门，
  两者是"或"关系。用户若觉得过松/过严，用 `img2img_from_quote` 切换。
- 代价说清楚：新默认下"回复一张图 + 说『这样好看吗』"不会再被拿去做图生图；而"把这张图改成
  水彩"能不能走图生图，取决于意图词命中或模型传参（双重保险）。

验证：

- `uv run --no-project --python 3.12 python -m compileall -q main.py` 通过；
- `tests/test_extract_images.py` 扩到 13 组：新增「split 分开返回自带图/引用图」、
  「引用图解析失败**不得**再用会话缓存兜底」（③ 由旧断言 `[newest]` 改为 `[]`）、
  「意图词判据 10 个正反例」（含用户原话「照片发我看看」「画一个变成人鱼的少女」
  「把头发改成粉色」→ 必须 False）、「v7.7.64 接线守卫」（判定段必须 `split=True`、
  旧兜底②文案必须已删、必须打最终结论日志）、「新配置键三处齐」（schema 默认值/选项 +
  `ConfigView.vue` `GROUP_META`——否则在 WebUI 会掉进「其他」分区）；
- `test_llm_tool_docstrings.py`（工具说明变更后仍可被 AstrBot 解析）、`test_static_lint.py`
  （pyflakes 11 文件 OK）、`test_multi_ref` / `test_session_isolation` / `test_third_party_flags` /
  `test_at_and_suppress` / `test_merge_ai_reply` / `test_force_draw` / `test_character` /
  `test_character_webui` / `test_workflow_v7` 等全过；
- 已知既有失败（**与本次无关**，已在 HEAD 上复现确认）：`tests/test_refine_fallback.py` 第 ⑨ 例
  `assert got.startswith("The image is")` 得到 `anima tags EN`（Qwen 文生图分支），留待后续单独查。

## v7.7.63（治「引用一条纯文字消息也被判成图生图」，按需取图不再回溯历史图源）

现象（用户日志实测，2026-10-13 21:11）：

- 用户发「照片发我看看」并引用了一条**纯文字**消息，明确只要一张新图，插件却判成图生图：
  `【取图】 图生图判定：显式 image=无、事件图 1 张、img2img_workflow='' → is_img2img=True（强信号=True）`，
  随后 `【绘图·解析】 未指定工作流，沿用本会话最近显式指定的文生图工作流=oqw21n` →
  `[图生图] 工作流「oqw21n」没有 LoadImage 类的图加载节点，无法做图生图` → **出图直接失败**，
  用户侧表现为「明明只让画张雪景，图没出来还说图卡了一下」。

根因（v7.7.61 新开的一条口子）：

- v7.7.61 把取图改成「预取零 IO、出图时按图源 id 拉取」后，`_extract_images` 的兜底①调的是
  `_ensure_recent_user_images(event, limit=1)` —— **没限定图源**。这个函数会遍历
  `g_image_sources[session]` 里**本会话最近 8 条登记图源**（老到新都查），于是：
  当前引用的消息（`Reply.id=1576887032`，链内只有 1 个文本组件）取不到图后，它继续往回捞，
  命中更早登记的 `reply:-604553423`，把那张**旧图**下载回来当作"本次消息的图"。
- 铁证：日志 `【取图】 按需拉取成功（reply:-604553423）` 与当前引用 id `1576887032` **根本对不上**
  —— 拉的不是本次引用的消息，而是会话历史里另一条带图消息。
- 该图进了 `event_images` → `strong_img2img=True` → `is_img2img=True` → 工作流仍按「文生图」
  解析（会话最近沿用的 `oqw21n`，Qwen Image 2.1，无 LoadImage 节点）→ 图生图校验直接失败。
- 这与 v7.7.59 修过的是**同一个坑**（当时闸门是「必须 `_ref_cands` 非空」），v7.7.61 重构时
  又从「按需取图」这一路漏了回来。

修复（后端 `main.py`）：

1. `_extract_images` 在扫组件时记录**本条消息自己的引用 id**（`_cur_reply_ids`）。
2. 兜底①的进入条件由「`has_reply`」改为「`_cur_reply_ids` 非空」，并用新增的 `sources=` 参数
   只查**本条消息引用的那条消息**：
   `await self._ensure_recent_user_images(event, limit=1, sources=[("reply", rid) ...])`。
   引用里真有图 → 照旧判图生图；引用是纯文字 → 一步都不往回捞，老老实实走文生图。
3. `_ensure_recent_user_images(event, *, limit=1, sources=None)`：不传 `sources` 时保持原语义
   （本会话全部登记图源），仅供**已判定图生图**的链路使用（`comfyui_draw` ⓿ / `/img2img` /
   放大抠图兜底 —— 那里就是要"把用户先发的那张图找回来"）；`_extract_images` 这种
   「判断本次到底有没有图」的场合必须显式限定。

边界与取舍：

- 只收紧「判断有没有图」这一路；已判定图生图之后的补图行为不变，多轮改图（用户先发图、
  后几轮只用文字说「再改改」）仍然照旧能回到最初原图，不受本次改动影响。
- 若某平台把「真·引用了带图消息」的 Reply.id 报成别的值（本插件无法兜底），现在会退化成
  文生图而不是拉一张不相干的旧图 —— 宁可少判图生图，也不要拿错参考图。

验证：

- `uv run --no-project --python 3.12 python -m compileall -q main.py` 通过；
- `tests/test_extract_images.py` 新增回归「③b：引用纯文字 + 会话历史里有更早的带图图源 →
  只查本条引用 id（`sources == [("reply","1576887032")]`）、不得拉到图」，全过；
  （顺带修正该测试里 `_ensure_recent_user_images` 桩的签名——它挂在假 self 的实例属性上、
  不做绑定，原签名多带一个 `self` 会抛 TypeError 被 `except` 吞掉，等于桩从未真正生效。）
- 既有自检 `test_multi_ref` / `test_session_isolation` / `test_third_party_flags` /
  `test_at_and_suppress` / `test_merge_ai_reply` / `test_force_draw` 全过。

## v7.7.62（出图收尾禁止复述开场白：治「同一句在回复里出现两遍」）

现象（用户日志实测两次，2026-10-10 19:27 / 19:40）：

- 出图后聊天里/语音里同一句开场白出现两遍：
  `好嘞~ 这就给X画一张专属画像！好嘞~ 这就给X画一张专属画像！好啦~ 给你画好啦，是个…哦~`。
- 同一轮日志里本插件 `【出图·回复】 未抑制` 打印的收尾文本只有**一份**那句开场白
  （`好嘞~ …！好啦~ …哦~`），而 cosyvoice 的 `合成文本(干净)` 是**两遍** —— 说明
  「两遍」不是本插件写出来的，是结果链里本来就有的两段。

根因（两层）：

1. **模型自己复述**：模型在「工具调用那一轮」先说了一句开场白 A（如
   `好嘞~ 这就给X画一张专属画像！`），工具返回后的收尾轮又把它带上，收尾文本 = `A + 新句 C`。
2. **AstrBot 把两轮正文合并进同一条回复**：非流式 + `provider_settings.buffer_intermediate_messages`
   （WebUI「合并 Agent 中间消息」）时，工具循环的中间轮文本会被缓冲，Agent 跑完后与最终轮
   合并成一条（`_merge_buffered_llm_chains` 直接 extend），于是结果链里是两个 Plain
   （`A` 与 `A + C`），下游按组件拼接即 `A A C`。
   - 同一现象在下游的表现：`astrbot_plugin_cosyvoice` 把 `A A C` 整条念/发一遍；本插件的
     合并钩子此时链上 Plain 已被 cosyvoice 摘走 → 日志显示「配文 0 字（AI 未配文）」。
   - 本插件在链上的痕迹只有「把图并进消息」，**没有写任何文字**，所以这轮重复与图片合并无关。

修复（后端 `main.py`，文生图 / 图生图两处成功返回文案同步改）：

- 成功返回里补一条硬约束：**不要复述 / 重复你调用本工具之前说过的那句话**
  （例如「好嘞~ 这就给X画一张专属画像！」），只接一句新的收尾，否则同一句会在同一条回复里
  出现两遍。原返回只要求「一句话自然收尾」，没有禁止复述，模型照抄了调用工具前的开场白。

边界与取舍：

- 这是**提示词层**的约束，能否 100% 生效取决于模型服从性；下游 `astrbot_plugin_cosyvoice`
  v2.3.1 已加「相邻重复块折叠」兜底（`_collapse_adjacent_repeats`），模型若仍复述也不会
  被念/发两遍。
- 若不想让中间轮正文被并进最终回复，可在 AstrBot WebUI 关掉「合并 Agent 中间消息」；
  关掉后中间轮正文会作为独立一条发出（形态变化，但不再并入同一条）。

验证：

- `uv run --no-project --python 3.12 python -m compileall -q main.py` 通过；
- 既有自检 `tests/test_at_and_suppress.py` / `tests/test_third_party_flags.py` 全过。

## v7.7.61（取图彻底按需：预取零 IO，只在图生图时用平台接口取图）

需求：v7.7.60 只做到"带图消息才预取"，用户要的是**只有真要图生图时才取图**——
"不需要每句话都取图，也不是有图的消息取图，而是需要图生图的时候才取图，
可以用一些接口去下载图片"。这版就是按这个来的。

做法（后端 `main.py`）：

1. **预取阶段零 IO**：三个预取钩子（每条消息 `event_message_type(ALL)` / `on_agent_begin` /
   `on_using_llm_tool`）统统只调 `_remember_image_sources(event)` —— 纯内存登记
   "以后可能要用的**图源 id**"，**不解析图片、不打平台接口、不下载任何东西**：
   - 本条消息**自带图片/卡片** → 记它自己的 `message_obj.message_id`（kind=`msg`）；
   - 本条消息**带了引用(Reply)** → 记被引用消息的 `Reply.id`（kind=`reply`）。
   去重、每会话最多 8 条、只留最近 40 个会话（`g_image_sources`）。
2. **出图时才真取图**：新增 `_ensure_recent_user_images(event, limit)`：
   `get_msg(id)` → 解析图片引用（复用 AstrBot 的 `OneBotClient` / `OneBotPayloadParser`）
   → `_image_to_local_path`（含图床 URL 兜底下载）→ 落盘。命中的路径写回
   `g_last_received` / `g_recent_user_images` 作为**结果缓存**，同一会话多轮改图不必重复拉。
3. **接入全部兜底链（5 处）**：`_extract_images`（引用解析失败时）、`/img2img` 入口、
   `_pick_recent_images`（放大 / 抠图）、`llm_draw` 的 ⓿补图、`llm_img2img` 的 ⓿补图。
   于是"不画图的会话"**一次网络请求都不会产生**。
4. `_extract_images` 由 `@staticmethod` 改为实例方法（要回调 `self._ensure_recent_user_images`）；
   删掉旧的预取实现 `_collect_user_images`。

降级与边界（都写进代码注释了）：

- 平台不支持 OneBot `call_action`（非 aiocqhttp 系）、或 AstrBot 内部结构变化时，
  `_onebot_client_for` 返回 None → 按需拉取直接返回空，退化成"取不到参考图→提示重发"，
  **不报错、不影响主链路**；全程 try/except。
- 代价：参考图现在**完全依赖"那条消息在平台上仍可取"**（`get_msg` 要能拉到、图床 URL 未过期）。
  平台撤回/过期/路径不可达时拿不到图——这是"零预取"的固有取舍，换来的是平时完全没有取图开销。
- 图源登记表在内存里，重启即清（与既有几个缓存一致）。

验证：

- `tests/test_extract_images.py` 扩到 10 组：新增**图源登记**用例（纯文本不登记 /
  自带图记 message_id / 引用记 reply id / 重复登记去重）与接线守卫（旧的
  `_collect_user_images` 不得回归、三个钩子都要登记、按需取图入口 ≥ 6 处）；
- 回归：`test_third_party_flags` / `test_at_and_suppress` / `test_session_isolation` /
  `test_multi_ref` / `test_force_draw` 全过；pyflakes 干净；compileall 通过。

## v7.7.60（取图改「按需」：不再每条消息都去打平台 API + 下载图）

现象 / 需求：消息端是 snowluma（aiocqhttp）时，群里每条**带引用**的消息都会触发取图，
日志/网络里能看到平台 API 往返与图片下载——哪怕这条消息跟画图毫无关系。用户诉求：
"需要取图的时候才去下载图片，而不是每句话都取图"。

根因（三处，全在"预取"上）：

1. `_msg_has_image_comp` 把**引用(Reply)**也算作"可能含图"→ 三个预取钩子（每条消息 /
   `on_agent_begin` / `on_using_llm_tool`）对**任何带引用的消息**都会走完整取图；
2. 取图里「引用图」要打平台 API（`extract_quoted_message_images`）拉被引用原消息，
   再按图床 URL `convert_to_file_path` / `_download_url_to_temp` **下载整张图**；
   而带引用的消息在陪伴/回复式聊天里极其常见，绝大多数根本不画图；
3. `on_using_llm_tool` 的预取**没有任何"含图"短路**——聊天里任何一次 LLM 工具调用
   （日程、表情包、知识库……不限画图工具）都会完整取一遍图；`_collect_user_images` 与
   `_capture_llm_event` 还各自在 `_extract_images` 之外**再单独跑一次引用解析**，
   等于每条消息两遍平台请求 + 两遍下载尝试。

修复（后端 `main.py`）：

- `_msg_has_image_comp` 新增 `include_reply` 开关，三个预取钩子一律传 `False`：
  **只有"消息确实自带图片/卡片"才预取路径**（本地文件已在 temp，解析≈零成本，且
  "用户真发了图"是跨消息改图（先发图→下一条说改）的可靠来源，必须保留）。
  仅带引用的消息直接跳过，打一条 DEBUG 日志（不刷屏）。
- 引用图的解析**一律推迟到出图那一刻**：`_extract_images` 内部本来就做引用回退，而画图
  指令/工具手里拿的就是那条消息的 `event`；LLM 工具路径还有 `_last_event_for(event)`
  （`on_using_llm_tool` 刚记下的同一条原始事件）兜第二遍。**这时才调平台 API / 下载**。
- 删掉 `_collect_user_images` 与 `_capture_llm_event` 里那两次多余的
  `_extract_quoted_images`（重复劳动）；`_capture_llm_event` 改为复用
  `_collect_user_images` / `_record_user_images`（顺带把 `g_recent_user_images` 也一起
  维护，与另两个钩子一致）。

边界与取舍（值得记下来）：

- 保留预取的是「消息自带图」——因为跨消息改图（用户先发图、AI 总结后调用工具）**只能**
  靠那时的缓存，不预取就会丢参考图（v2.2.32 的历史教训）。
- 放弃预取的是「仅引用」——好处是每消息零请求；代价是"引用一张图 → **下一条**消息才让画"
  这种玩法不再有兜底（引用图不在后续消息体内），会退化成文生图或提示重发参考图。
  同一消息里"引用图 + 让它画/改"不受影响（那时才解析，路径也最准）。
- 出图能力与画质完全不变，改的只是"什么时候去拿图"。

验证：

- `tests/test_extract_images.py` 扩到 9 组断言：新增组件判定（图片/纯文本/引用，
  以及 `include_reply=False` 时引用**不算**自带图）、三个钩子必须传
  `include_reply=False`、`_extract_quoted_images(` 只允许剩"1 处调用 + 1 处定义"
  （防重复解析回归）；
- 回归：`test_third_party_flags` / `test_at_and_suppress` / `test_session_isolation` /
  `test_multi_ref` / `test_force_draw` 全过；pyflakes 干净；compileall 通过。

## v7.7.59（修：明明只让画个塔罗牌，却被判成图生图并注入旧图）

现象（`logs/20261010-1.log` 完整复现）：用户在群里用星语抽签，星语按契约调用
`comfyui_draw`（`source` + `raw_prompt` + 一条自带的塔罗牌提示词），**没有任何图生图意图**，
结果日志显示：

```
【取图】 引用图解析失败，兜底最近用户发的图: [5 张（含一张 GIF）]
【取图】 完成：共取得 5 张图片
【工具·llm_draw】 图生图：LLM 指定工作流「oqw21n」为文生图工作流（无 image_node 配置），
                   回退到默认图生图工作流「动漫图生图」
【绘图·开始】…图生图=True
```

即：走「动漫图生图」工作流、注入了用户早先发的旧图（GIF 首帧被转 webp 当参考图）。
用户原话只是「小叽占卜」，完全没提图。

根因（两层，都在 `_extract_images` 的历史兜底上）：

1. **兜底条件过宽**：原逻辑是「消息里带 `Reply` 组件 + 取不到图 → 回退本会话最近用户图」。
   它无法区分「引用了一张图但解析失败」和「引用的是纯文字消息」——后者也会触发。
   于是**会话历史里只要有过图**，用户消息一旦带了引用（哪怕引用的是别人的一句话），
   文生图请求就被判成图生图。星语那条命令恰好是回复某条带图的消息，且引用图在平台侧
   只剩文件名（`/AstrBot/data/temp/media_image_....jpg` 本地不存在）→ 解析失败 → 命中兜底。
2. **兜底范围过宽**：命中后把会话里最近 **5 张**全部塞进参考图列表，多图工作流会把
   与本次画面毫不相干的旧图（甚至动图首帧）当参考图注入。
3. 放大器：`llm_draw` 把「事件里取到图」当作**强信号**（`strong_img2img = bool(event_images)`），
   而这个强信号本身包含兜底来的历史图 —— 兜底图一旦产生，就一定翻成 `is_img2img=True`。

修复（后端 `main.py`）：

- **兜底必须「引用里确有图」**：新增 `_ref_cands` 判定，只有引用消息里确实存在图片组件
  （即"用户想引用的那张图"存在、只是路径没解析出来）才允许回退历史，且**只取最近 1 张**
  （最近那张才是他刚发、想引用的那张）。引用纯文字消息 → 不再兜底。
- **外部插件调用不自动取图**（`comfyui_draw` / `comfyui_img2img` 两处）：外部调用方传进来的
  `event` 是「它自己的触发消息」（星语/日程抽签的那条命令消息、伴侣的伪事件），与"这次要
  画什么"无关；要参考图就显式传 `image`（对接文档 §5 本就如此要求）。命中时打一条 INFO：
  `【取图】 外部插件调用（source/external）：跳过从事件自动取图；需要参考图请在 image 参数里显式传入`。
- **补一条判定日志**：`llm_draw` 在算出 `is_img2img` 时打印判定依据
  （显式 image / 事件图张数 / img2img_workflow / 强信号与弱信号），以后这类问题一眼可定位，
  不必再靠翻十几种日志倒推。
- 原生（不带 source）对话的行为只在「引用**纯文字**」这一种情形变化（不再误判图生图）；
  「引用一张图改一改」照旧走图生图（引用图优先，v7.7.35 语义不变）。

验证：

- 新增 `tests/test_extract_images.py`（AST 抠真代码 + 组件替身，7 组断言）：无引用不兜底、
  引用纯文字不兜底、引用图解析失败只兜底最近 1 张、消息内图片正常取出、引用图优先于新发图、
  无 sid 不兜底、两个工具入口都必须有「外部调用不自动取图」守卫；
- 回归：`test_third_party_flags` / `test_at_and_suppress` / `test_multi_ref` /
  `test_session_isolation` 全过；`test_static_lint`（pyflakes）干净；
  `uv run --python 3.12 -m compileall main.py` 通过。

## v7.7.58（跨插件协议：取图开关从「中文口令」改为显式 `external` 参数）

现象 / 需求：「这次出图要不要把图片路径交回给调用方」一直由
`source == "我会永远陪着你"`（`SOURCE_COMPANION_PLUGIN`）这个**字面量**决定。
于是三个调用方（伴侣插件、萌萌星语、萌萌日程）都得在自己的配置/代码里抄一串与它们
毫无关系的中文；而 `docs/cross-plugin-draw-guide.md` §3 同时写着「建议用各插件自己的
标识」——按那条建议做反而拿不到路径。字段名（`source` = 来源）、文档口径、代码行为
三者互相矛盾，是协议没收敛的直接后果。

根因：`source` 一个字段背了三种职责——①标识（日志 / 榜单审计）、②「第三方调用」开关
（非空即默认静默、跳闸门 / 白名单 / 已读回执、不掺和图文合并）、③「图由调用方发」
开关。①②本来就按字段判断，③却退化成字符串相等，而且散落在 12 处。

修改（后端 `main.py`）：

- 新增模块级 `_is_external_call(source, external)` 作为**唯一**判定入口；
- `comfyui_draw` / `comfyui_img2img` 各新增 `external: bool = False`；两个闸门 helper
  （`_draw_single_max` / `_draw_run_check`）接受同名参数并由工具层透传；
- 12 处散落的 `source and source.strip() == SOURCE_COMPANION_PLUGIN` 全部改走 helper；
  局部变量 `is_companion` 更名 `is_external`（语义从"伴侣插件"回到"外部调用"）；
- `_silent` 的默认值由「非空 `source`」改为「外部调用判定」——外部调用默认静默，语义更准；
- **历史值继续兼容**：`source="我会永远陪着你"` 仍等价于 `external=True`（伴侣插件在
  `_Refs/` 只读参考目录里，没法跟着改），老调用方零感知；
- `external` 刻意**不写进 docstring 的 `Args:` 段**：那段是 AstrBot 生成 LLM 工具 schema
  的唯一来源，不写 = 模型看不到这个参数，避免模型幻觉出 `external=true` 造成
  「图已生成、却谁都没发给用户」的静默失败（这类故障日志 `status=ok`、磁盘有图、群里没图）;
- 文档 `docs/cross-plugin-draw-guide.md` 的 §2 / §3（含新增 §3.1 历史值兼容）/ §3.2 /
  §4 / §5 / §6 全部改口径：取图靠 `external=True`，`source` 只填自己的标识。

为什么不用「任何非空 `source` 都返回路径」这种更省事的规则：`source` 是身份字段、谁都会传，
一旦兼任行为开关，一次误传就是「图躺在磁盘上没人发」；而且会把「第三方待遇 + 由本插件代发图」
这个组合从契约里删掉——想拿路径就必须放弃第三方待遇。行为开关必须是显式参数。

验证：

- `tests/test_third_party_flags.py` 新增 `test_external_call_helper`（显式开关优先 /
  只传 source 标识**不**返回路径 / 历史字面量兼容 / 容忍空白），并给
  `test_signatures_and_wiring` 加两条回归守卫：`external` 必须在两个工具签名里、
  且**不得出现在 docstring 中**（防模型可见）；body 里不得再出现散落的字面量比较；
- `tests/test_llm_tool_docstrings.py`：8 个工具的 schema 全过，`comfyui_draw` 仍是 19 项、
  `comfyui_img2img` 仍是 9 项（证明 `external` / `source` / `silent` / `raw_prompt`
  都没进模型可见参数表，改动没有扩大模型的权限面）；
- 顺手修 `tests/test_at_and_suppress.py`：v7.7.57 引入的模块级常量 `_DRAW_SENT_FRESH_SEC`
  没有注入测试命名空间 → 方法内抛 `NameError` 被自身 `except` 吞掉 → 断言静默失效
  （表现像"抑制功能坏了"，其实是测试失真）。现在从 `main.py` 原样取值注入；
- `uv run --no-project --python 3.12 python -m compileall main.py` 通过。

影响面：伴侣插件的行为完全不变；萌萌星语与萌萌日程改用 `source="<自己的名字>" +
external=True`（各自仓库随版本发出），此后萌绘日志里的 `来源=` 才能正确区分是哪家调的。

## v7.7.57（修：残留画图标记误吞普通对话的 AI 收尾回复）

现象：私聊里 AI 的正常文字回复整条消失，日志只有
`【出图·回复】 本轮图已发出（含 @/配文为同一条）→ 抑制 AI 收尾回复（45 字）`，
但本轮根本没有出图（无 `【绘图·开始】`、无 `【出图·合并】`），用户什么都收不到。
且偶发——同一会话大多数对话正常，隔一阵子莫名吞一条。

根因：`_suppress_draw_reply`（`on_llm_response`）的抑制条件是两个**会话级**内存标记
同时存在：`g_draw_agent_sessions[sid]`（出图入口 `_do_draw` / `_do_draw_nai_style` 打标）
与 `g_draw_sent[sid]`（图片实际发出时 `_mark_draw_sent` 打标）。二者的唯一清除点是
`on_agent_done`——它只在 Agent run（LLM 工具循环）结束时由框架触发。于是：

1. 凡**不走 Agent run 的出图路径**（`/画`、`/img2img`、NAI 指令、story 循环等直接调
   `_do_draw` 的入口），图发出后 `on_agent_done` 根本不会触发，两个标记**永久残留**；
2. 框架时序是先 `on_llm_response`（抑制处）后 `on_agent_done`（清除处），残留标记
   对下一轮普通对话「毒发一次」：误判为「本轮图已发出」→ 文本回复被清空 → 本轮又
   没有图 → 用户什么都收不到；这轮结束时它自己的 `on_agent_done` 把标记清掉，
   之后又正常，所以表现为偶发；
3. 两个标记都没有任何超时机制（`_DRAW_RUN_TTL = 900` 只管出图闸门 `_draw_run`，
   不涉及这两个字典），`g_draw_sent` 存了时间戳却从不校验新鲜度。

修复（后端 `main.py`，双保险）：

- **轮次隔离**：新增 `on_agent_begin` 钩子 `_reset_draw_marks_on_agent_begin`，
  每轮对话开始（进 LLM 前）清掉上一轮残留的两个标记。本轮若真出图，画图入口 /
  工具调用会重新打标（`on_agent_begin` 先于本轮所有 LLM 调用），正常抑制不受影响；
- **新鲜度兜底**：`_suppress_draw_reply` 在抑制前校验 `g_draw_sent` 时间戳，
  距图片发出超过 `_DRAW_SENT_FRESH_SEC`（300 秒，收尾回复本应秒级跟出）即视为
  非本轮出图，放行回复并顺手清掉过期标记。

验证：`uv run --no-project --python 3.12 python -m compileall main.py` 通过；
抑制路径新增两条「未抑制」日志（残留标记 / 时间戳过期），便于日后排查。

## v7.7.56（修：新版工作流「跟随基础工作流」时误报「放大模型配置不完整」）

现象：新版工作流（引用基础工作流）什么都没配、放大沿用「跟随基础工作流」，
每次出图都收到告警：

```
【放大模型】 配置不完整：需同时填写「放大模型节点」和「放大模型名称」才会生效，
当前仅填了其中一项，已忽略。
```

根因：新版工作流的 `upscale_node_id` **不是用户填的**——`_load_from_base` 会把基础
工作流解析注记里的放大加载器节点（`roles.upscale.loader`）自动写进这个键，好让
「跟随 + 换模型」时那段旧版替换逻辑（`workflow_builder.set_upscale_model`）能直接复用。
但紧接着的旧版校验块只认识「两个键都由用户手填」的语义，于是看到「有节点、没模型名」
就判成配置不完整。基础工作流里只要内置了放大链（UltraSharp 等），这条告警就会在
**默认配置下每次都刷**。

修复：

- 把放大替换的判定抠成纯函数 `_upscale_replace_plan(wf)`，明确区分新旧工作流，
  返回 `(节点ID, 模型名, kind, 是否新版)`，kind ∈ `replace` / `hint` / `legacy` / `none`：
  - 新版 + 两者齐备 → `replace`（跟随基础工作流时换掉内置放大模型，行为不变）；
  - 新版 + 只填了模型名 → 静默：基础图有放大链时该链已生效；没有链时「跟随」本就
    没有去处，仅给一句可行动提示（想放大请把「放大模式」选「注入放大链」），
    且仅在跟随模式提示——绕过是故意不用、注入失败已由 `_apply_base_overrides` 报原因；
  - 新版 + 什么都没配（**本次告警的来源**）→ `none`，彻底静默；
  - 旧版只填一项 → `legacy`，沿用历史告警与原提示文案。
- 新版工作流「节点不存在」那条告警同样收窄为只在旧版触发（新版节点 ID 是解析产物，
  不存在只说明基础图没有可替换的放大节点，不是用户填错）。

测试：新增 `tests/test_upscale_replace.py`（ast 摘出纯函数跑真代码，3 组全过，
含本 bug 的回归用例）；`tests/test_workflow_v7.py` 15 组全过。

## v7.7.55（修：v7.7.54 的中文覆盖压不住规范文档，Qwen 文生图仍输出英文）

现象：v7.7.54 发布后实测——日志里 `正文语种=中文` 已生效，但改写结果仍是英文长段
（`The image is a vertical anime-style tarot card illustration, …`）。

根因：v7.7.54 只在任务提示里**追加**了一段「语言覆盖」说明，而规范文档
`skills/qwen-image/qwen-image-t2i.md` 全文有**五处**写死英文的硬条款
（输出契约表「语言：**英文**」、「描述正文**永远英文**」、「**推荐保留英文骨架**」、
检查项「正文**全程英文**」等）。18KB 的长文档里多处一致的要求，
比结尾追加的一段说明权重高得多，LLM 顺从了文档。

修复（双保险）：

- **规范文本原地改写**：lang=中文 时把 t2i 规范（含内置精简规则 `_QWEN_RULE_T2I`）
  里五处英文条款逐字 replace 成中文条款（replace 无命中也无害，文档可继续手工编辑）；
- **输出前最后一刻强调**：在 `用户需求` 之后、`提示词：` 之前插入
  「整段正文必须用中文」的收尾指令——英文示例句式只作结构参照，一律转写成中文表达。
  生成点距离最近，权重最高；
- 已用临时脚本校验五条替换源串与规范文档逐字匹配后删除。

英文优先语种 / 旧数据未配时行为不变（不改写规范文本、不加收尾指令）。

## v7.7.54（修：Qwen 底模配了「优先语种=中文」，`/画` 还是把提示词写成英文）

现象：底模库把 Qwen Image 2.1 配成语种「中文/英文、优先中文」，但 `/画` 指令出图时
中文 brief 依然被改写成了约 20 句的**英文**长段——「优先语种」配置像没配一样。

根因：底模库的「优先语种」（`priority_lang`）**从头就没接进出图前的提示词整理链**，
它只被用在两处：打日志、给 llm 工具的说明文字。真正的改写链路是硬编码的：

- `_llm_refine_prompt` 里 `_must_en = ... or (_qwen and not _qwen_edit)`——
  Qwen 文生图无条件判成「必须英文」；
- `_rewrite_to_qwen_llm` 使用的规范文档 `skills/qwen-image/qwen-image-t2i.md`
  写死「语言：英文」，内置兜底规则 `_QWEN_RULE_T2I` 同样写死「正文永远英文」；
- 于是改写走英文，且改写失败时还会触发「中→英」兜底翻译，一路错到底；
- 连 llm 工具说明都自相矛盾：风格段写「约 20 句英文长段」，紧接着又一行「优先语种：中文」。

修复：

- `_rewrite_to_qwen_llm` 新增 `lang` 参数：优先语种为「中文」时在任务提示里注入
  **最高优先级语言覆盖**——整段正文用中文撰写，规范文档「语言：英文」作废，
  长度/结构/方位短语/观察式陈述/禁比例画质词等其余规范照旧，画面内文字仍保留原文字系统；
- `_llm_refine_prompt`：读取底模库 `priority_lang`，`priority_lang=中文` 时
  Qwen 文生图不再判「必须英文」，中→英兜底翻译也不再触发（Qwen-Image 参考原生支持中文，
  喂中文不会崩）；`英文`或旧数据未配时维持原行为；
- `_try_qwen` 把语种传给改写函数并写进日志（`正文语种=中文`），便于排查；
- llm 工具说明（`comfyui_workflows` 列表）Qwen 风格描述改为「正文语言按下方优先语种」，
  消除与「优先语种：中文」的矛盾；
- `basemodel_store.py` 默认底模条目描述、`_conf_schema.json` 的 `prompt_skill` hint 同步改口径。

不受影响：图像编辑（正文随指令语言）、角色设定板（本来就纯中文）、标签系底模的英文标签翻译。

测试：`tests/test_workflow_v7.py` 15 组全过；`uv compileall` 语法自检过。

## v7.7.53（角色卡「启用」开关改为彻底停用：关闭后 AI 也查不到卡片了）

现象：把 `character_card.enabled` 关掉后，自动注入确实停了，但 AI 对话出图**还是会用角色卡里
的外观**——出图时 AI 主动调 `comfyui_character`（action=get/list）把锚点标签翻出来写进提示词，
等于没关干净。

根因：`enabled` 只挡了「自动注入」一条路（`character.resolve_hits` 在关时返回空），其余三个口子照开：

1. **LLM 工具 `comfyui_character` 没有 enabled 门槛**——读/写都通，AI 随时能把卡片内容查出来；
2. **`comfyui_draw` 的工具描述仍宣称**「角色卡片是最高优先级来源……想看锚点就调
   `comfyui_character`（action=get）」——等于在系统提示词里引导模型去查卡；
3. **角色设定板**（`_char_sheet_context`）与**提示词扩写**（`_known_character_names`）不看开关，照读卡片。

修复（`enabled` 语义改为**总开关 = 彻底停用**）：

- `llm_character`：`enabled=false` 一律拒绝，返回「已关闭」提示并嘱咐模型按用户描述写外观；
- `/角色` 指令：`enabled=false` 整体拒绝（查/改都算）；
- `_char_sheet_context` / `_known_character_names`：`enabled=false` 返回空；
- `comfyui_draw` 工具描述补一句「功能已关闭时本段无效，不要再尝试角色卡工具」；
- `_conf_schema.json`：`enabled` 的 hint 改写（想「不自动注入、但保留 AI 查询/管理」→ 保持
  enabled 开、改关 auto_inject）；`auto_inject` 的 hint 修准（关闭 = 不注入只记日志，AI 仍可主动查卡）。

顺带：FeaturesView（更多功能页）「绑定工作流」下拉的空值从 `""` 改为 `null`——n-select 绑空串
会出现幽灵清空按钮，v6.1.2 在角色卡页踩过的同一个坑；`test_character_webui` 里针对旧版页面写法
的过时断言同步更新为新形态守卫。

测试：`test_character`（99 例）、`test_character_webui`（109 例）、`test_matting`（9 组）、
`test_static_lint` 全过。

## v7.7.52（修：关了「卡片里显示提示词」，抠图卡上还是挂着提示词）

现象：配置 `pre_draw_card.show_prompt`（「卡片里显示提示词」）关掉后，出图卡确实不带提示词了，
但**抠图**发出的卡片照旧有提示词——**处理中卡**的参数胶囊里一行「提示词 xxx」，
**结果卡**底部还有一个「提示词」节。

根因：这个开关只在 `_send_draw_card` 里生效，且只清了 `info["prompt"]` **一个字段**。
而提示词在卡片里有**三处载体**：

1. `prompt` —— 出图卡 / 失败卡的正文提示词区（**只有这一处受开关控制**）；
2. `params` 里的「提示词 xxx」**参数胶囊** —— 抠图处理中卡把提示词塞在这里
   （`main.py` 抠图分支 `_send_draw_card` 的 params 列表）；
3. `sections` 里 label 为「提示词」的**节** —— 抠图结果卡走**报表卡渲染器**
   `save_report` / `render_report`，提示词是独立 section，**此前完全不看开关**。

修复：新增 `ComfyUIDrawPlugin._card_hide_prompt(info)`（静态方法），一次性抹掉上面三处痕迹；
`_send_draw_card` 与 `_send_report_card` 在 `show_prompt` 关闭时统一调用它
（返回**浅拷贝**，不改调用方传进来的 info）。纯展示层改动，存档 / 图库 / 操作日志里的提示词不受影响。
同步把 `_conf_schema.json` 里该开关的 hint 写清楚「作用于所有卡片，含抠图的参数胶囊与结果卡提示词节」。

测试：`tests/test_matting.py` 新增第 9 组（正文 / 参数胶囊 / 报表节全清 + 浅拷贝 + 空值容错）；
`tests/test_static_lint.py`（pyflakes 11 文件）、`tests/test_draw_card.py` 全过。

## v7.7.51（撤回 v7.7.49 的「绘图帮助卡重写」）

`/绘图帮助` 恢复为「随包静态图（`assets/draw_help.png`）+ 文字兜底」，不再运行时渲染帮助卡——
该重写确认不需要，按其反向提交整体撤回；其余功能与配置不受影响。

## v7.7.50（群聊出图：把 **AI 自己那句配文** 与图片合并成一条消息）

需求澄清：要的是 **AI 配文**（AI 生成的那句话），不是插件的固定话术。v7.7.48 的「固定兜底配文 +
抑制 AI 回复」方向错了——正确做法是**把 AI 的回复本身并进图片消息**。

- 新增配置 **`image_caption.merge_ai_reply`**（默认开）：
  AI 对话出图时图片**先不发**，等 AI 那句回复生成后，在 AstrBot 的
  `on_decorating_result`（发送消息前）钩子里把「**@触发者 + AI 配文 + 图**」合成**一条**消息发出；
- 实现要点：
  - 图片暂存于会话队列（`g_pending_images`），**同一轮多张**（prompts 多条）追加进同一批，
    最终一条消息发多张；
  - 暂存时清掉「图已发出」标记 → 抑制逻辑不会把 AI 配文吞掉（那句正是要合并的配文）；
  - **兜底绝不丢图**：本轮结束（`on_agent_done`）若仍未合并，延迟 3 秒后直接补发；
    新一批出图前若发现上一批残留，先补发再暂存；
  - **流式输出**下框架不保证该钩子可用，检测到流式就直接发图（避免文本重复）；
  - 第三方插件调用（带 `source`）、静默生图（`silent`）、指令出图（`/draw` 等）**不合并**，行为不变；
  - 钩子用 `_hook_register("on_decorating_result")` 注册 → 老版本 AstrBot 没有该钩子时自动退化为
    「图片立即发出」，不会炸插件；
- **`image_caption.fallback_caption` 默认改为留空**：不再塞固定话术，配文以 AI 那句为准
  （想固定一句的人仍可自行填写）；
- 「抑制 AI 收尾回复」（`suppress_reply`）保留，语义变为「合并关闭时才需要」——开启合并后
  AI 的话已经并进图片消息，不再是重复内容；
- 新增日志 `【出图·合并】`：暂存张数、合并结果（含配文长度与前 40 字）、兜底补发原因。

副作用说明：合并后的消息走 AstrBot 正常回复通道，**本插件的「自动撤回」对它不生效**（其余出图路径不受影响）。

测试：新增 `tests/test_merge_ai_reply.py`（2 组 13 例）：暂存接管条件（AI 路径 / 第三方 / 静默 /
合并关闭 / 非图片）、同轮追加、合并链路顺序（@ → AI 配文 → 图）、AI 未配文、流式跳过、
无暂存不动、兜底补发。

## v7.7.48（修：v7.7.47 的「一条消息」没生效 —— 抑制条件太严 + 缺默认配文）

用户实测群里依然两条消息。根因两条：

1. **抑制条件太严**：v7.7.47 要求「配文已随图发出」才抑制 AI 收尾回复，而 AI **经常不填
   `caption`**（工具说明里一直是"可选"）→ 条件不成立，那条带 @ 的文本照旧发出。
   现在放宽为「**本轮图片消息已发出**」即抑制（不论有无配文）——图片都发出去，AI 再补一句
   「给你画好啦～」本质就是重复；
2. **图片消息可能一个字都没有**：AI 不填 caption 时，图片消息里没文本，"一条消息"看着仍像
   「图 + 另一条文字」。新增配置 **`image_caption.fallback_caption`**（默认 `给你画好啦～`）：
   AI 没填时用这句兜底，多句用 `|` 分隔随机挑一句；留空 = 不加配文。

同时修/加强几处：

- 抑制时**连流式的 `result_chain` 一起清**（只清 `completion_text` 时，流式输出仍会把文本发出去）；
- 抑制判定保留两道闸：不在画图流程里（普通对话）不动；带工具调用的那次（画图请求本身）不动；
  图片没发出去（NSFW 拦截 / 出图失败）时**保留** AI 回复，不静默吞掉；
- 新增发送侧日志便于排查：`【出图·发送】` 打印本次是私聊/群聊、是否 @、配文来源（AI 配文 /
  出图小报告 / 默认配文 / 无）与「本条即完整出图消息」；`【出图·回复】` 打印本次是抑制了收尾
  回复，还是**因何未抑制**（不在画图流程 / 图未发出 / 带工具调用）；
- 工具说明同步：caption 未填时说明「插件会用默认配文兜底」。

测试：`tests/test_at_and_suppress.py` 扩到 3 组（新增流式 cleanup、图未发出保留回复、
默认配文兜底的内置默认 / 多句随机 / 留空不加）。

## v7.7.47（群聊出图：图片消息 @ 触发者 + 抑制重复的 AI 收尾回复 → 一条消息搞定）

此前群里出图是两条：「图片」一条（插件主动 `event.send` 发出，**不带 @**）+「AI 收尾回复」一条
（走 AstrBot 回复通道，**带 @**）。现在合成一条：**@某人 + 配文 + 图**。

- 新增配置 **`image_caption.at_user`**（默认开）：群聊出图消息链**最前面**插入 `At(触发者)`；
  私聊不加；取不到用户 id、或旧版 AstrBot 没有 `At` 组件时自动原样发送（不报错）。
  生效范围：ComfyUI 出图、平台出图、图片放大、抠图的结果图（出图卡片/报表卡不受影响）。
- 新增配置 **`image_caption.suppress_reply`**（默认开）：配文已随图发出后，AI 再单独回一句
  「给你画好啦～」属于重复内容 → 在 `on_llm_response` 里把那次收尾文本清空
  （AstrBot 对空 `completion_text` 不会发送任何消息，所以是「不发」而不是「发空消息」）。
  仅当三个条件同时成立才动手：① 本会话处于画图 run（画图工具调用时打过标）；
  ② 配文**确实**随图发出过（图文消息成功发送时打标，本轮结束自动清）；
  ③ 本次响应**没有工具调用**（带工具调用的那次是画图请求本身，绝不干预）。
  任何异常都放行原文，绝不吞掉正常回复；配置可关。
- 工具说明强化：`comfyui_draw` / `comfyui_img2img` 的 `caption` 从「可选但推荐」升级为
  **强烈建议填**，并写明「群里会自动 @ 触发者」与「重复的收尾回复会被插件压掉」——
  引导模型把想说的话写进 caption，而不是事后另发一条。
- 新增 `tests/test_at_and_suppress.py`（2 组 11 例）：@ 前缀的群聊/私聊/配置关/不重复/
  无 uid/组件不可用，以及抑制回复的三条件、带工具调用、未发配文、非画图 run、配置关闭。

## v7.7.46（第三方插件调用新增两个参数：`silent` 静默生图 / `raw_prompt` 跳过 LLM 处理）

`comfyui_draw` 与 `comfyui_img2img` 都支持，专为其它插件接入设计（AI 自己调用不受影响）：

| 参数 | 默认 | 效果 |
| --- | --- | --- |
| `silent` | **带 `source` 即默认静默** | 静默生图：不发处理中卡 / 排队提示 / 失败卡 / 结果卡 / 结果文字小结，**图片仍按 source 规则发送或返回路径**。显式 `silent=false` 可恢复提示。 |
| `raw_prompt` | `false` | 提示词已由调用方自己的 LLM 润色 + 翻译完成 → 本次跳过本插件的 LLM 处理：Anima/Qwen 规范改写、**翻译兜底**、短描述扩写全部不做，直接用传入的 `prompt`（画质前缀等本地规则保留）。 |

实现要点：

- 静默用「event 上的 trace 标记 + `_wrap_silent` 异步作用域」实现：在发卡（`_send_draw_card`）与发文字（`_send`）
  两个公共出口短路，迭代结束 / 异常 / 生成器关闭都会清理标记，不污染同一 event 的后续流程；
  后台续画（`_draw_continue`）同样带静默与 raw_prompt（连「正在生成剩下的 N 张」「已经画好」两句也不发）；
- `raw_prompt` 贯穿三条链路：ComfyUI 主链路（不调度 `_llm_refine_prompt`）、平台链路（NAI/OpenAI 兼容同样跳过）、
  提示词丰富化的 **LLM 扩写**（`_boost_positive(skip_llm=True)`，画质前缀保留）；
- 新增 `_coerce_bool_flag`：第三方经工具机制 / JSON `extra_params` 传参时布尔常是字符串，
  `"false"` 直接 `bool()` 会变成 True —— 统一解析 `true/false/1/0/是/否`，无法识别时用默认值；
- 文档 `docs/cross-plugin-draw-guide.md` 新增「3.1 两个可选参数」小节 + 工具参数表 + `extra_params` 示例；
- 新增 `tests/test_third_party_flags.py`（5 组）：布尔解析、静默时 `_send` 不发文字、`_wrap_silent`
  作用域与清理、`skip_llm` 跳过扩写、签名与接线（`_do_draw` / 平台 / 续画 / boost 全覆盖）。

## v7.7.45（修：v7.7.44 的「关联 skill」下拉只出现在旧版工作流表单里）

工作流编辑弹窗对**新版**（引用基础工作流）与**旧版**是两套表单：
新版是分页签结构（基础信息 / 提示词 / 尺寸 / 采样器 …），旧版是线性表单。
v7.7.44 的「关联的提示词 skill」下拉只加进了旧版那一份 → 新版工作流看不到这个选项。

- 新版表单的**「提示词」页签**补上「关联的提示词 skill」下拉（与旧版同一份选项与说明）；
- 旧版表单保留该下拉（旧版工作流同样受支持）；
- 顺带核对整条链路：后端读的是工作流条目自身的 `prompt_skill`（与是否引用基础工作流无关），
  前端列表直接来自配置、无字段过滤 → 新版/旧版都能生效。

注：顺手想在新版表单加「Anima 工作流」开关，核实后发现新版的标签系身份由基础工作流底模
**强制覆盖**（`wf["is_anima"] = _tag_style`），手动开关会被无声忽略，故未加（避免误导）。

## v7.7.44（工作流可「关联 skill」：每个工作流指定用哪套提示词规范）

工作流条目新增 **`prompt_skill`（关联的提示词 skill）**，比「按底模 + 意图自动判定」更明确、可控。

| 取值 | 行为 |
| --- | --- |
| `auto`（默认） | 按底模与提示词自动判定（沿用 v7.7.42/43：Qwen 系底模走 Qwen 规范；说到三视图/设定板走设定板规范） |
| `off` | 不用任何 skill 规范，回到原有逻辑（标签系改写 / 写实清理 / 翻译） |
| `qwen-t2i` | Qwen-Image **文生图**参考格式（约 20 句英文长段、不写比例与画质套话） |
| `qwen-edit` | Qwen-Image **图像编辑**规范（正文随指令语言、多图用 `<image1>`、只改点名属性） |
| `character-sheet` | 角色设定板规范（纯中文三视图/四视图设定板） |

- **显式指定不吃底模**：给非 Qwen 底模的工作流也能挂设定板/Qwen 规范；
- 触发口径：显式关联时**原生调用也一律生效**（纯英文也按规范走一遍）；`auto` 沿用旧口径
  （含中文才改写 / 设定板意图无条件改写）；
- `off` 时完全不碰 skill 规范（连 Qwen 系底模也不按参考格式改写）；
- 「第三方插件调用时用 LLM 整理」关闭时仍以该开关为准（原样使用调用方提示词）；
- WebUI：工作流编辑弹窗新增「关联的提示词 skill」下拉；列表卡片上非 `auto` 会显示
  `skill：xxx` 标签；插件配置页（AstrBot 配置）同样有该下拉。

测试：新增「关联 skill」用例组——显式指定（设定板/Qwen 文生图/Qwen 编辑/off）的解析、
非 Qwen 底模挂设定板生效、非法值回落 auto、端到端（显式 off 走原有清理、显式 qwen-t2i +
有输入图仍按文生图规范）。测试直接摘 main.py 里的真实解析函数执行，不复制一份逻辑。

## v7.7.43（Qwen-Image 画角色设定板：接入「角色设定板」规范）

用 **Qwen-Image 家族底模**画角色设定板（三视图 / 四视图 / 设定图 / 设定板 / 人设图…）时，
提示词改用**角色设定板规范**改写（纯中文专业设定板提示词）。

- **触发**：底模判定为 Qwen-Image 家族（见 v7.7.42）+ 提示词里有设定板意图
  （`设定板|设定图|三视图|四视图|多视图|正侧背|character sheet|turnaround` 等），
  第三方插件调用与原生调用都生效（原生纯英文也改写，因为意图已明确）；
- **规范来源**：`skills/character-sheet/character-design-sheet.md`（随包发布，**改文件即可换规范**），
  缺失时用内置精简规则。输出遵守该规范：左侧主视觉大立绘 + 档案 + 配色卡、右上三视图并排、
  右中面部/头部特写、右下细节小图横排、底部武器/纹理/装备/特效横条；白底 / 东方玄幻两模板；
  CG（默认 2.5D）/3D/真人三模式；角色 DNA 锁定（≥20 项，三视图严格一致）；**通篇中文、无英文标签**；
- **角色卡资料融入**：提示词里点名了角色卡（名字/别名）时，把该卡的**中文设定说明 + 已确认
  外观锚点**作为素材交给 LLM 一并写进设定板——锚点里的英文标签被明确要求**转写成中文**
  （而不是像以前那样事后把英文标签直接追加进提示词）；
- **设定板模式下跳过英文锚点标签注入**：设定板规范要求通篇中文，事后再追加英文标签会破坏它；
  角色资料已在改写阶段融入，所以把注入让开（日志会写明「跳过锚点标签注入」）；
- 设定板场景**不做英文翻译兜底**（该规范就是要中文）；改写失败就保留原文，绝不阻断出图；
  关闭「第三方调用时用 LLM 整理」时同样尊重配置，不改写、也不翻译；
- 给 LLM 的「可用工作流清单」与底模库里 Qwen 条目的说明同步补上「画设定板走设定板规范」。

测试：`tests/test_refine_fallback.py` 新增 **5 组**设定板分支（规范改写 / 失败保留中文 /
关闭整理不动 / 非 Qwen 底模不启用 / 原生英文仍改写）+ 设定板规范文档读取校验 + 角色卡资料
上下文校验（点名才带、英文标签须转写）。

## v7.7.42（Qwen-Image 接入参考格式提示词规范）

底模为 Qwen-Image 家族时，提示词改用**参考格式规范**改写（规范文档随包发布，可自行替换）。

- **规范来源**：`skills/qwen-image/qwen-image-t2i.md`（文生图）、`qwen-image-edit.md`（图像编辑）
  —— 两份文档本就是「可直接作系统提示词」的写法，插件直接把它作为系统提示交给 LLM；
  文件缺失时退回内置精简规则。改文件即可换规范，不用改代码；
- **两种模式自动分流**：无输入图 → 文生图规范（约 20 句英文长段、不写比例与画质套话、
  背景紧接开篇、方位短语 8–14 个、光照单独成句、画面内文字直双引号单语）；有输入图（图生图）
  → 图像编辑规范（只改点名属性、其余按输入图保真、正文语言随指令、多图用 `<image1>` 引用）；
- **触发**：第三方插件调用（整理开启时）按规范改写；原生调用（/draw 等）**含中文**时同样改写，
  纯英文不打扰。底模库「提示词风格」新增 **Qwen-Image（参考格式长描述）** 选项（内置 Qwen 条目
  已改为此项），未显式配置时按底模/工作流名含 `qwen` 自动识别；
- **回退链沿用 v7.7.41**：文生图正文必须英文 → 改写失败/无模型时回退**翻译**；图像编辑正文
  允许中文 → 改写失败保留原文。关闭 LLM 整理时，Qwen **文生图**含中文仍走翻译，编辑不动；
- 给 LLM 的「可用工作流清单」里，Qwen 底模的风格说明也换成了参考格式描述。

测试：`tests/test_refine_fallback.py` 扩到 **14 组**（新增 Qwen 文生图/编辑/失败回退/关闭整理/
原生改写）+ 规范文档读取校验（确认真读到 `skills/qwen-image/`，而非悄悄退回内置规则）。

## v7.7.41（第三方调用回退链细化：LLM 整理失败/关闭时，必须英文的工作流仍走翻译）

判定「必须英文」= 工作流底模为标签系（`is_anima`，Danbooru 系底模）——喂中文必然出废图。

1. **LLM 整理失败 → 回退翻译**：第三方调用 + 标签系时，改写无可用模型/超时/异常不再
   直接放行原文，而是回退走一次**翻译**（`_translate_prompt`），中文提示词照样变成
   英文标签；
2. **关闭 LLM 整理 ≠ 可以喂中文**：`third_party_llm_refine=false` 时，写实/自然语言系
   工作流原样使用（中文可直接用）；**标签系工作流若提示词含中文，仍自动翻译**——
   这条兜底不能省；
3. **平台链路同样对齐**：NAI（标签系平台）在整理关闭或整理失败时，含中文走翻译；
   OpenAI 兼容/自定义（自然语言系）不翻译；
4. 调度条件同步细化：第三方调用 + 关闭整理 + 无需英文时不再空转一次整理 task；
5. 新增 `tests/test_refine_fallback.py`：8 组覆盖（改写成功/回退翻译/关闭整理/纯英文
   原样/非标签系原样/原生调用/翻译失败保留原文），用 ast 摘真实函数 + fake self 跑。

## v7.7.40（新配置：可关闭「第三方插件调用时的 LLM 提示词整理」）

此前第三方插件（伴侣等）调用本插件画图时，提示词**必定**经 LLM 整理（Anima 工作流改写
为 Danbooru 英文标签、其它工作流清理为写实中文），只有超时配置、无法关闭。

- 新增 **`third_party_llm_refine`**（出图行为组，默认开）：关闭后第三方调用**原样使用**
  调用方传来的提示词——不调 LLM、不改写、不清理；原生指令（/draw 等）不受影响；
- ComfyUI 主链路与生图平台链路两处都已受控；日志会写明「已按配置跳过 LLM 整理」。

> 注：若连「提示词丰富化（LLM 扩写/画质前缀）」也想去掉，那是独立开关
> （配置项 → 提示词丰富化），与本次这项互不影响。

## v7.7.39（图生图支持自定义尺寸：自动拨「尺寸来源开关」）

Qwen 2.1 Edit 这类工作流的 latent 挂在 **ComfySwitchNode** 上：`switch=false` 走参考
latent（尺寸跟参考图，多图=图1），`switch=true` 走 EmptyLatentImage（自定义尺寸才生效）。
此前图生图一律不注入宽高，用户传 `--w/--h` 也无效。

- 新增 `workflow_builder.find_size_switch` / `set_size_switch`：通用识别「`switch` 为布尔 +
  `on_true`/`on_false` 两路、恰好一路是 EmptyLatentImage」的切换节点（两路同为 latent 的
  歧义结构不识别）；
- **联动规则**：图生图时用户**显式**传了尺寸（`--w/--h` 或比例词命中）→ 自动拨开关到
  EmptyLatentImage 侧并按分辨率机制注入宽高；没传 → 开关写回 `false`，尺寸=参考图；
  **没有开关的工作流行为完全不变**；工作流配的 max_width/max_height 此时同样生效；
- **卡片尺寸对应**：自定义尺寸时「尺寸」显示注入值（与实际输出一致），「输入」仍是
  参考图尺寸；未传尺寸时「尺寸」=参考图尺寸（多图=图1）；
- 新增开关识别/拨动测试（含两路皆 latent 的歧义结构不识别）。

## v7.7.38（WebUI：新版工作流编辑弹窗也加「参考图上限」）

v7.7.37 只把「参考图上限（多参图生图）」加到了旧版节点配置区——新版工作流
（绑基础工作流）的编辑弹窗「基础信息」tab 现在同样有该输入（0/留空 = 沿用全局）。

## v7.7.37（参考图上限改在工作流条目里配置）

- 出图工作流条目新增 **`max_refs`**（编辑弹窗「节点配置」区，参考图节点旁）：本工作流
  多参图生图单次最多取几张参考图（1~8）；0 或留空 = 沿用全局「出图行为 → 图生图参考图
  上限」（默认 3）；
- 全局 `img2img_max_refs` 保留，作为未单独配置的工作流的默认值。

## v7.7.36（WebUI：工作流列表卡片也显示「多参」标识）

基础工作流列表有「多参图生图（N 路）」标签，「工作流」页的卡片此前只在详情里体现——
现在图生图工作流绑定了多参基础工作流时，列表卡片在「图生图」旁也会显示「多参」小标签。

## v7.7.35（新功能：多参考图图生图——多图自动扩节点 + 图片选择器）

支持**多参图生图**工作流（条件节点带 `images.image_N` 动态输入，如 **Qwen Image 2.1
Edit**，提示词里的「图N」按顺序对应第 N 张参考图）：

- **解析器**：识别 `images.image_N` → roles 记 `multi_image` 标识（节点/路数），类型仍为
  图生图；WebUI 基础工作流列表显示「多参图生图（N 路）」标签；
- **注入**：用户一次发 M 张图时，插件**自动复制工作流里的 LoadImage + 缩放节点链**
  （如 `LoadImage → ImageScaleToTotalPixels`，缩放参数原样拷贝）扩出 M−N 路，按顺序接线
  `images.image_2..M`——单图与旧工作流行为完全不变；
- **引用图优先**：取图顺序改为「引用消息里的图 → 本条消息附带的图 → 兜底历史」
  （引用是主体、新发的是辅助；行为变化：引用 A 图 + 自发 B 图时单图工作流现在取 A）；
- **`--图` 图片选择器**（`/图生图` 与 `/draw`，别名 `--图片`/`--refs`/`--参考图`）：
  `--图 2` 取第 2 张、`--图 2,4` 第 2 和 4 张、`--图 2-4` 范围、`--图 -1` 倒数第一；
  序号对应提取顺序（引用图在前）；
- **数量上限**：新配置 `img2img_max_refs`（出图行为组，默认 3，1~8），超出取前 N 并提示；
- 新增 `tests/test_multi_ref.py`：解析器标识、扩节点（链复制/接线/参数拷贝/ID 不冲突）、
  选择器、硬件名精简等五组测试。

## v7.7.34（绘图状态：系统 caption 拆两行）

`Windows 11 专业工作站版` 这类 caption 拆成两行：`系统 Windows 11` + `版型 专业工作站版`，
避免长 caption 在窄格里被截断；`版本`（display_version 25H2）行不变。

## v7.7.33（绘图状态：系统名与版本号分行展示）

系统节拆行：`系统`（caption，如 Windows 11 专业工作站版）、`版本`（display_version，
如 25H2；没有时用完整 version）、`已运行`——之前挤一行超长被截断。

CPU 温度说明：字段是 `host.thermal.cpu_package_c`，Windows 上需要中转站装
LibreHardwareMonitor 才有数值（纯 WMI 拿不到，接口返回 null 时行自动隐藏）。

## v7.7.32（绘图状态：风扇节回归 + 内存 /monitor 兜底 + 系统版本多候选）

1. **风扇节回归**：读 `host.fans.system`（机箱风扇 RPM，文档 3.2.1）与 GPU 风扇候选，
   多个风扇用 `/` 分隔；没有数据整节跳过；
2. **内存 /monitor 兜底**：host 里字段名无文档明文，多候选拿不到时退 `GET /monitor`
   （`ram_used_gb` / `ram_total_gb` 为文档明义字段必有）；CPU 占用同样用它兜底；
3. **系统版本多候选**：`host.os.caption` + `display_version` → 没有再用 `version` /
   `edition` / `build` 兜底。

## v7.7.31（绘图状态：硬盘显示剩余空间、系统节不显示主机名、接文档新字段）

按更新后的中转站文档（3.2.1）对接：

1. **硬盘显示剩余空间**：「剩余 剩余GB / 总量 GB」+「已用」（free 字段缺失时按 总-已 推算）；
2. **系统节不显示主机名**，改为：`系统`（`host.os.caption` + `display_version`，如
   「Windows 11 专业工作站版 25H2」）+「已运行」时长；
3. **CPU 温度接文档真实字段**：`host.thermal.cpu_package_c`（CPU 封装温度——Windows 上
   需中转站装 LibreHardwareMonitor 才有值，纯 WMI 拿不到时该字段为 null、行自动隐藏）。

## v7.7.30（绘图状态：边框跟主题、设备信息精简与字段容错）

1. **节边框跟随主题**：区块描边从固定灰改为「主题强调色混底色」；
2. **「风扇」节换成「系统」**（放设备首位：主机 / 系统 / 已运行时长）——风扇转速
   中转站基本不提供，拿不到就一直空着没意义；
3. **显卡拆行展示**：型号 / 利用率 / 显存 / 温度 各一行（之前挤在「状态」一行）；
4. **硬件型号精简**：`12th Gen Intel(R) Core(TM) i7-12700F` → `i7-12700F`、
   `AMD Ryzen 9 7950X 16-Core Processor` → `Ryzen 9 7950X`、
   `NVIDIA GeForce RTX 4090D` → `RTX 4090D`（`_short_hw_name`，CPU/GPU 各一套规则）；
5. **CPU 字段容错扩充**：型号/占用/温度/核数按多组候选字段名读取（host.cpu.*、
   cpu_name、processor…），中转站版本不同字段名可能不同；`/device` 原始响应会
   落盘到插件数据目录 `device_sample.json`——若某行仍显示不出来，把这个文件发
   维护者即可精准适配。

## v7.7.29（报表卡改版：图标徽章 + 4 列网格；/绘图状态 按 mockup 重排）

**报表卡渲染器**（`draw_card.render_report`，/绘图统计 等同步受益）：

- 每节标题带**图标徽章**（主题色圆角块 + 白色线性图标：CPU 芯片/显卡/内存条/风扇/
  硬盘圆柱/ComfyUI 方块/队列/对勾/奖杯/柱状图，自绘几何图形，不用 emoji 字体——
  seguiemj 小字号会糊成色块）；
- 节进 **4 列网格**：`sections[]` 新增 `span`（跨 1~4 格，缺省 0=通栏单列，旧数据完全
  兼容）、`icon`（显式指定图标，缺省按标题关键字猜）；**同行节等高**；
- 行 label 左对齐、值右对齐、**anchor 同基线**（旧版 y 偏移不一致导致的歪斜）；
- 右上胶囊改**不透明**强调色混白底——RGBA 上画半透明会丢 alpha 变纯色块、吞掉同色文字。

**/绘图状态**（按确认的 mockup 重排）：

- 只探「当前默认服务器」，状态与延迟进右上角胶囊（`正常 · 23ms` / `🔴 不可达`），
  不再列出所有服务器；
- 中转站设备拆五块：**CPU（型号/占用/温度）、显卡（型号/利用率/显存/温度）、内存、
  风扇（转速）、硬盘**——字段全部容错读取，中转站没提供的整节跳过（CPU 温度/
  风扇/硬盘容量取决于中转站 `/device` 是否给出）；
- 去掉 CosyVoice 状态（暂不展示）；「生图限额」改为「**生图统计**」（今日/昨日/累计，
  不再展示限额配置与管理员豁免）；
- **热门工作流 TOP3**（今天，含平均耗时）与生图统计并排一行。

## v7.7.28（重写 /绘图状态：接入中转站 TaskHub 辅助接口）

服务器若是中转站（TaskHub），`/绘图状态` 现在会调用它的 **`GET /device`**（本机 + 上游
一次采样，8s 超时、失败静默跳过），卡片在原有「服务器 / 生图限额」之外新增：

- **设备状态**：显卡型号、利用率、显存（可用/总量）、温度、功耗；CPU 占用、内存
  （多卡只展示第 1 张并注明总数，缺项字段自动跳过——老卡没有风扇转速等不报错）；
- **ComfyUI**：是否可达、版本、上游队列（执行中/排队）；
- **CosyVoice**：是否可达、模型是否加载、真实采样率、音色数；
- **调度队列**：排队/运行中、有效并发（GPU 过载自动降并发后的值）、累计入队/完成；
- **上游自检**：自检等级与异常条数，warn 以上列前 3 条（如显存过低、prompt 丢失）。

其余改动：

- **去掉「管理员豁免」**——生图限额一节不再展示该行（内部权限细节，不该对外）；
- 直连 ComfyUI（非中转站）的服务器没有 `/device`（404），按原样只展示服务器状态，零影响；
- 文字版同步：服务器行下方缩进展示设备摘要与 ComfyUI/CosyVoice 状态。

## v7.7.27（修 Bug：放大/抠图 NSFW 群白名单 + 参考图归档缺失 ＋ 放大倍率/护栏细化）

### 修 Bug

1. **放大/抠图的 NSFW 拦截不认「允许发 NSFW 的群白名单」**：出图与取图链路一直有查
   `_nsfw_group_allowed`，放大/抠图两处漏了——白名单内的群也被拦。已对齐。
2. **图生图的参考图在图库显示缺失**：放大/抠图只对 temp 输入图算哈希写进 `ref_sha256`、
   从不归档输入图 → ref 指向不存在的记录，大图的参考图永远加载失败。现在先把输入图
   归档成**用户图**（带 user_id 归属），ref 指向真实记录；归档失败时退回算哈希（留日志）。

### 图片放大 · 倍率与护栏细化（v7.7.27）

1. **倍率支持小数**：允许列表、默认倍率、指令参数全程按数值处理——允许列表填
   `1.5,2,2.5,3` 即可；只支持整数倍率的工作流不填小数即可。指令写法 `1.5x` / `x2.5` /
   `2.5倍` / `--倍率 2.5`；**裸数字位置参数只认整数**（裸 `2.0` 这类歧义 token 留给
   工作流名，如「VOSR 2.0」）。卡片/日志显示自动省去多余的 `.0`。
2. **回退原则细化（就近向下优先）**：请求倍率不在允许列表里时，选 **≤ 请求值的最大
   允许倍率**（2.7×→2.5×、5×→4×）；列表全都更大时取最小值；尺寸护栏降档同样优先在
   允许列表内选（放不下 3× 就先试 2.5× 再试 2×）。
3. **尺寸护栏按条目覆盖**：每个放大条目可单独配护栏档位（8g/12g/16g/自定义四个上限），
   留空沿用全局——不同工作流显存开销不同时各配各的。
4. **倍率字段手动指定（进阶）**：条目里可手动填「节点 ID + 输入框名」覆盖解析器的自动
   识别（解析不到或识别错时救场），两项都填才生效。

## v7.7.26（图生图卡片尺寸：输入与输出分开显示 + 参考图读取失败留痕）

处理中卡的「尺寸」从 v7.7.22 起就是**输入图（参考图）尺寸**（图生图不注入宽高，
尺寸由参考图决定）。这轮补两处让人不再困惑：

1. **结果卡区分「输入」与「尺寸」**：结果卡显示的是**实际输出尺寸**（工作流内部有
   放大/缩放时 ≠ 参考图尺寸，这是真实值不是显示错误）。图生图的结果卡现在会多一个
   「输入 832×1216」胶囊与「尺寸（输出）」并排，一眼看清两者关系；
2. **参考图尺寸读取失败留痕**：此前 Pillow 读参考图失败是静默回退（卡片退回显示
   工作流配置尺寸、看不出原因），现在打 warning 日志（含路径与原因）。

## v7.7.25（新增：结果卡关闭时的文字小结也可关闭 —— 完成后只发图）

「出图卡片」配置新增 **`result_text`**（默认开）：关闭「出图完成发结果卡」后，三条链路
（出图 / 放大 / 抠图）会用一行文字小结兜底；不想要这条文字的人把它也关掉即可——
**完成后只发图片本身，不再有任何附加消息**（处理中卡、失败卡不受影响）。

## v7.7.24（修 Bug：放大/抠图卡片右上角排队信息 + 抠图结果卡不认开关）

1. **处理中卡右上角恢复「排队 N」**：放大/抠图此前写成「有排队才显示排队、否则显示
   倍率/步数」，与出图链路（v7.4.6 起恒显「排队 N」，0 也显示=空闲一目了然）不一致。
   现在三条链路统一恒显「排队 N」；倍率/步数本来就在参数胶囊里，不占右上角。
2. **抠图结果卡不认「出图完成发结果卡」开关**：放大结果卡一直有先查
   `_card_would_send(event, "done")`，抠图漏了——关了开关抠图还是发卡（放大退文字，
   行为不一致）。已对齐：开关关闭时抠图同样退一行文字小结。

## v7.7.23（更多功能弹窗表单补字段间距）

弹窗表单是 `:show-feedback="false"`——naive-ui 的字段间距靠 feedback 占位区撑着，
关掉后 form-item 自身没有 margin，字段全贴在一起（竖排说明后尤其明显）。

- 普通字段加 `margin-bottom: 18px`；栅格内改用 `n-grid` 的 `:y-gap="14"`（清零内部
  margin，避免叠加）；说明文字与控件的距离不变。

## v7.7.22（修 Bug：图生图标识全显示成「文生图」+ 图生图卡片尺寸改用输入图 + 图库大图显示参考图尺寸）

1. **修「工作流」页类型标识**：新版条目（绑基础工作流）没有 `image_node` 字段，
   列表/详情的「图生图/文生图」判定只认旧版字段 → 新版全显示「文生图」。
   改为旧版认 `image_node`、新版看绑定的基础工作流解析出的 `roles.kind`。
2. **图生图信息卡片的尺寸**：图生图输出尺寸由参考图决定（插件本来就不注入宽高，
   `v7.0.18` 行为），卡片却显示工作流配置的默认宽高（没配时兜底 512），有误导。
   改为图生图时**直接显示输入图（参考图）尺寸**（`_in_w/_in_h`）；文生图行为不变。
3. **图库大图看参考图尺寸**：大图查看器的「参考图」标签旁现在会显示参考图尺寸
   （如 `参考图 1024×1536`）。`gallery/image?meta=1` 本来就返回图库记录（含 w/h），
   前端之前只取了 `data_url` 把 meta 丢了；点击参考图/结果图交换主次时尺寸跟着走。

## v7.7.21（修 Bug：弹窗里字段说明跑到控件右边 —— 上次的 :deep 方案没生效的真因）

v7.7.19 就想修「弹窗表单里说明文字排在控件右侧」，但当时把 CSS 钩子挂在
`.feat-modal` / `.bw-modal`（弹窗卡片根节点）上——**naive-ui 的弹窗是 Teleport 渲染，
scoped 的 `data-v` 属性不会可靠地落在卡片根上**，规则虽然编译进了产物却匹配不到 DOM，
于是说明还在右边（用户截图实锤）。

- 钩子改挂到**槽内容**上（必然带 `data-v`）：FeaturesView 弹窗内容包一层
  `<div class="feat-form">`、BaseWorkflowsView 的两个 `<n-form>` 加 `class="bw-form"`，
  规则从它们出发 `:deep(.n-form-item-blank)` 强制竖排（控件在上、说明在下）；
- 同页 `.sec-title`（同为槽内容）的样式一直生效，佐证这个挂法可靠；
- 已核实产物里规则为 `.feat-form[data-v-…] .n-form-item-blank{…}`。

## v7.7.20（修 Bug：/抠图 NameError + GIF 取首帧接入放大/抠图 + 静态检查兜底）

1. **修 `/抠图` 必炸的 NameError**（线上报错）：v7.7.16 把抠图改条目式时参数从 `wf_spec`
   改名 `spec`，函数体里漏了一处——`compileall` 不报、一跑就炸。已修复，并新增
   **pyflakes 静态检查测试**（`tests/test_static_lint.py`，拦截 undefined name 级别的硬伤，
   这类错误编译期抓不到）。
2. **GIF 取第一帧接入「图片放大」与「抠图」**：`_gif_to_first_frame` 此前只接在图生图链路，
   用户给 /放大、/抠图 发 GIF 会把动图原样上传。现在两条链路与图生图同一处理：GIF 先取首帧
   转静态图再上传/归档（无 Pillow 环境降级原样上传）。
3. **顺手清掉静态检查扫出的 4 处存量雷**（都是特定分支/错误处理路径里才炸的）：
   - `_serialize_loras_text` 漏了 `self`（loraon/loraoff 持久化一调就 TypeError）；
   - 图生图「上传参考图失败」的失败卡引用了不存在的 `_size`（报错时二次崩溃）；
   - `/图库 搜索` 的结果行用了未定义的 `is_admin`（检索路径必炸）；
   - WebUI 两个日志回退点用了不存在的 `_log`、分享令牌作废路由调了不存在的 `_read_json_body`。

验证：pyflakes 全仓清零（11 个核心文件）；全套回归通过。

## v7.7.19（修布局根因 + 列表可直接设默认 + 删除加确认）

三个反馈：

1. **弹窗里的字段说明（hint）显示在控件右边**——根因：naive-ui 表单项内容区
   （`.n-form-item-blank`）默认**横向 flex**，控件和说明被排成一行。v7.7.17 只调了宽度与分组，
   没打中这个根因，抱歉。现在在「更多功能」与「基础工作流」两处弹窗里强制内容区**竖排**
   （控件在上、说明在下），一处 CSS 修掉所有表单项。
2. **「默认」标识在列表里看不到/不好设**：条目卡片新增**「设为默认」按钮**（绿色，仅图片放大、
   非默认的条目显示），点了立即生效并保存；默认条目显示绿色「默认」标签。（表单里的开关保留。）
   如果之前开了开关列表也没显示标签：请**更新插件后强制刷新页面（Ctrl+F5）**——浏览器缓存旧
   前端产物也会造成这类"改了没生效"。
3. **删除功能没有确认**：现在点「删除」先弹确认框（提示删除后对应指令不可用、绑定的工作流不受
   影响），确认后才删。

纯前端改动；vite build 通过。

## v7.7.18（图片放大条目：选工作流自动填内置倍率 + 「设为默认」开关，去掉 vosr2 默认名）

三个反馈一起修（都是「更多功能 → 图片放大」条目表单）：

1. **选了放大工作流后表单没被填充**：现在换绑工作流时会把**工作流内置倍率**自动填进
  「默认放大倍率」——优先取可写倍率字段的当前值（SeedVR2 的 `resize_type.multiplier=2`、
   VOSR2 连的 `easy int`），其次从放大模型名识别（`4x-UltraSharp.pth` → 4×）；
   字段说明里会显示「工作流内置：4×」供对照。`allowed_scales` 不自动填（容易误约束）。
2. **不要默认叫 vosr2**：新建条目的名称默认改为「图片放大」（抠图条目是「抠图」），
   占位符同步；schema 的 `name` 默认值也从 `vosr2` 改为 `图片放大`。
3. **缺「默认放大工作流」开关**：图片放大条目新增 **「设为默认放大功能」** 开关
   （「基本」区，启用旁）——发 `/放大` 不点名时**优先用设为默认的那条**（没设默认回落
   第一个启用的，行为向后兼容）；保存时自动保证**所有图片放大条目里只有一条默认**
   （把另一条设为默认会自动取消这条的），条目卡片上显示绿色「默认」标签。

验证：`test_image_upscale.py` 补 3 组默认优先级断言（默认优先 / 默认条目停用回落 / 点名最优先）；
schema 校验、全套回归、前端 vite build 通过。

## v7.7.17（优化「添加/编辑功能」弹窗的表单布局）

- 弹窗给足宽度（`min(760px, 94vw)`）——此前没有设宽，两列网格在窄弹窗里全被压成单列、
  字段排布参差；「＋ 添加功能」的功能选择面板单独收窄到 `min(520px, 94vw)`；
- 表单分区：**基本**（功能名称 + 启用并排一行、绑定的工作流）/ **放大参数**或**抠图参数**
  （带小节标题虚线分隔）；
- 所有输入控件统一 `width: 100%`（此前超时是 220px、其余 100%，宽窄不一）；
- 「种子策略」的说明挪进自己的表单项（此前悬在两个网格之间）；「固定种子值」也补了说明；
- 标题行下加功能类型标签 + 指令用法一句话；表单关掉校验占位（`show-feedback=false`）更紧凑；
- 抠图的「不放大」开关行改为开关 + 行内说明的对齐排布。

纯前端样式/结构调整，不改任何行为；vite build 通过。

## v7.7.16（抠图改为「＋ 添加功能」条目式，不再页面预置）

**反馈**：抠图不该在「更多功能」页里预置一块固定表单，应该和图片放大一样——点右上角
**「＋ 添加功能」**，在功能类型里选「抠图（去背景）」新增一条、各自配置、单独启用/禁用。

### WebUI（「更多功能」页）

- 移除预置的抠图卡片；**「＋ 添加功能」面板新增「抠图（去背景）」选项**（✂️），
  选定后进配置弹窗：名称 / 启用 / 绑定的抠图工作流（下拉，只列「解析通过 + 带图输入」的）/
  **不放大** / 步数 / 提示词 / 超时；
- 条目列表按类型渲染：图标（🔍 / ✂️）、类型标签、参数摘要（放大=倍率/允许倍率/种子；
  抠图=步数/提示词/不放大）、绑定校验标签（绑错类型/没图输入/解析失败都会标红说明）；
- 编辑弹窗按类型显示不同字段；抠图换绑工作流时仍会**自动把工作流的步数与提示词填进表单**，
  并显示工作流当前值（含预处理缩放节点的目标像素）；
- 兼容迁移：`features` 里没有抠图条目、但存在 v7.7.13~v7.7.15 的单条 `matting` 配置时，
  自动折算成一条并提示「保存一次完成迁移」。

### 后端（与图片放大同一套条目机制）

- `_matting_entries()`：从 `features` 里取 `kind=matting` 的条目（含旧配置折算）；
- `_resolve_matting_entry(spec)`：指令点名（功能名 / 条目 key / 绑定的工作流名·ID）> 第一个启用的；
  全部停用、点名不存在、没配置条目都给明确文案；
- `_matting_base_of(entry)`：解析条目绑定的基础工作流（校验：解析通过 + 带图输入 + 不是放大类）；
- `_do_matting` / `/抠图` 改为按条目取参数（步数 / 提示词 / 不放大 / 超时），卡片与日志带上功能名；
- `_conf_schema.json`：移除独立 `matting` 配置块，`features` 模板的 `kind` 增加 `matting` 选项、
  并补上 `steps` / `prompt` / `no_upscale` 三个字段（标注「仅抠图用」）。

### 验证

`tests/test_matting.py` 重写为条目式（8 组）：解析 / 条目读取（含旧配置折算）/ 挑条目（点名·停用·
不存在·无条目）/ 条目绑定校验（放大类·无图输入·解析失败·多候选）/ 注入 / 不放大 / 真实入库链路 /
指令别名。全套回归通过；compileall、schema 校验、前端 vite build 通过。

## v7.7.15（修 Bug：连传两个工作流时后一个会把前一个覆盖掉）

**反馈**：上传基础工作流时，点「解析并入库」后弹窗不关闭；再选另一个文件点入库，
**会把上一次入库的那条覆盖掉**。

原因（两处叠加）：

1. **前端**：入库成功后弹窗没关、表单没清空，且选文件时是「名称框非空就不更新」——
   第二次选文件仍沿用**上一个文件的名字**；
2. **后端**：入库按**显示名**撞名判定，撞上就 `UPDATE` 覆盖，而上传路由又把
   「已覆盖更新同名基础工作流」这句提示丢掉了 → **静默覆盖**（连同那条记录的封面、底模关联一起冲掉）。

### 修复

- **前端**：「解析并入库」成功后**关闭弹窗并清空表单**；选文件时按「名称是空的、或还是上次
  自动填的那个（= 用户没手改）」刷新名称；并把**真实文件名**一起提交（此前恒为空串）；
- **后端**：`WorkflowStore.import_json_ex()` 明确区分两种情况并返回 `info`：
  - **同名 + 同一文件名**（或两边都没有文件名）→ **覆盖更新**（重复上传同一文件的新版本，
    粘贴 JSON 更新同名条目的老用法也照旧）；
  - **同名但明显是另一个文件**（两边文件名都非空且不同）→ **新增**，名字自动去重成 `xxx (2)`，
    旧记录不受影响；
  - 上传接口返回 `updated` / `renamed` / `name`，WebUI 据此提示
    「已覆盖更新同名工作流「x」」（黄色警告）或「同名工作流已存在，已新增为「x (2)」」；
- `import_json()` 保留为兼容包装（老调用方仍拿 `(id, roles, error)`）。

### 验证

`tests/test_workflow_v7.py` 新增第 15 组：同名同文件 → 覆盖更新（id 不变）；同名不同文件 →
新增且名字去重、旧记录的文件关联与内容不变；粘贴 JSON（无文件名）同名 → 仍覆盖更新；
历史记录 `file_name` 为空 + 同名新上传 → 覆盖更新（不产生重复）；兼容包装仍返回三元组。
全套回归通过、compileall 与前端 vite build 通过。

## v7.7.14（抠图新增「不放大」：小图不再被预处理缩放插值放大）

**背景**：抠图工作流里常加一步「缩放图像（像素）」（`ImageScaleToTotalPixels`，如
`megapixels=1.25`）来统一工作分辨率。它按**总像素**归一化，不分大小一律缩放——**小图也会
被插值放大**到目标像素：输出比输入大，细节并不会变多（边缘反而可能更软）。

### 1. 「更多功能 → 抠图」新增开关「不放大（小图保持原尺寸）」（默认开）

- 规则：**目标像素 = min(输入图像素, 工作流原目标)**
  —— 小图保持原尺寸（只按边长对齐微调，最多差几十像素），大图仍按原目标缩小
  （显存保护完全不变，6000×4000 依旧被压到 ~1.25MP）；
- **输入本来就 ≥ 工作流目标时不碰节点**（工作流自己会缩，改写无意义，也避免把 INT 字段写成浮点）；
- 关掉 = 完全照工作流原值跑（一个字节都不碰）；工作流没有这类节点时本项自动无效；
- 处理中卡片会多一个「预处理 0.26MP（未放大）」胶囊，结果卡的「抠图」一节会多一行
  「预处理缩放 0.26MP（未放大）」，日志同步写明 `不放大：输入 0.26MP → 目标 0.26MP（工作流原目标 1.25MP）`。

### 2. 解析器：新增「预处理缩放」注记

- `_find_pre_scale`：从图输入节点**顺流 BFS**，找到离它最近的「类名像缩放（scale/resize）+
  带目标像素字段」的节点，记为 `roles.pre_scale = {node, field, default, unit, default_mp,
  class_type, steps_field, steps_default}`；
- 只认「总像素」类字段（`megapixels` / `max_total_pixels` / `total_pixels` / `target_pixels`），
  并按单位统一换算成 MP（`megapixels` 是 MP，其余是绝对像素）；`width`/`height` 类的普通
  `ImageScale` 不会被误判；
- 纯增量注记：没有这类节点时不产生该键，既有工作流的解析结果逐字不变。

### 验证

- `tests/test_matting.py` 新增第 5 组（解析出 `pre_scale` 注记；小图 512×512 → 写 0.26MP、
  800×1200 → 写 0.96MP；输入 ≥ 目标（3000×2000 / 1024×1536）→ 不碰节点；关掉「不放大」→
  不碰；尺寸读不到 → 不碰；无该节点 → 不报错；px 单位字段回写为**整数**）；
- 全套回归通过（`test_workflow_v7` 14 组、`test_image_upscale`、`test_draw_card`、
  `test_prompt_boost`、`test_prompt_guard`、`test_force_draw` 等）；
- compileall、schema 校验、前端 vite build 通过（产物已含「不放大」开关）。

用法：把带预处理缩放的抠图工作流**重新上传**一次（roles 是上传时解析的，「重新解析」不会读磁盘新文件），
再到「更多功能 → 抠图」确认「不放大」是开的即可。

## v7.7.13（新功能：抠图——带提示词的编辑/抠图工作流 + 「更多功能」新增抠图配置区）

**需求**：把「抠图 / 去背景」工作流（如 Qwen Image 2.1 Edit：提示词 `Remove the background, and
output a PNG image`）做成独立功能——用户带图发 `/抠图` 就能去背景，**不用传任何参数**；
步数与提示词可配置，**默认取工作流里的值并自动填进表单**。

### 1. 新指令 `/抠图`（别名 `/抠像`、`/去背景`、`/去背`）

- 取图与出图/放大同一套：消息内图片 / 引用消息里的图 / 本插件最近生成的那张；
- 执行链路与出图**完全独立**：只写「输入图 + 步数 + 提示词」三处——宽高、LoRA、采样器覆盖、
  提示词丰富化一概不碰（抠图的构图与分辨率由工作流自己决定：Qwen Edit 系拿参考图编码出的
  latent 当输入，硬改宽高反而会把构图弄坏）；
- 权限总闸（白名单/黑名单）、生图限额、NSFW 护栏、图库归档、配额计数、自动撤回与出图同一套；
  归档走 `os.replace` 原样搬运，**PNG 透明通道不会被重新编码丢掉**；
- 等待上限用本功能自己的 `timeout`（默认 300 秒），不套出图那套「单张等待硬上限」；
- 结果发**报表卡**（输入 / 输出 / 步数 / 耗时 + 提示词 + 工作流），画不出来退回一行文字；
  处理中卡写明输入尺寸、步数、工作流与提示词。

### 2. 「更多功能 → 抠图」配置区（单条配置）

- 字段：启用 / **绑定的抠图工作流**（下拉，只列「解析通过 + 带图输入」的工作流）/
  **采样步数** / **提示词** / 等待超时；
- **默认值取工作流里的**：选定工作流时**自动把工作流的步数与提示词填进表单**，并显示工作流的
  当前值供对照；另有「从工作流填充步数与提示词」与「清空（用工作流原值）」两个按钮；
- 步数 / 提示词**留空 = 沿用工作流原值**（后端只在配置有值时才写入），所以什么都不填也能直接跑；
- 绑错会当场说清：绑到**放大类**、绑到**没有图输入**的工作流、绑定的已删除或解析未通过，
  都给出针对性文案；库里有多个候选且未绑定时提示去指定。

### 3. 解析器：roles 记录「工作流当前提示词」

新增 `roles.positive.default_text` / `roles.negative.default_text`——工作流里现在写着什么，解析时
就记下来，供「更多功能」表单预填。纯增量字段，不影响任何既有判定。

### 验证

- 新增 `tests/test_matting.py` 5 组：抠图工作流解析（图输入 / 采样器 / 提示词与步数默认值）、
  挑工作流（ID / 名字 / 包含 / 唯一 + 放大类·无图输入·解析失败·无候选·多候选六种失败文案）、
  注入（步数 → 采样器、提示词 → 正向节点，**留空不动**，无注记不报错）、
  真实入库链路（上传 → 预填数据可用 → 挑中 → 注入，并断言模型/CLIP/VAE 资源节点没被动过）、
  指令别名与参数剥离（6 组）；
- `tests/test_workflow_v7.py` 两处精确断言同步补上 `default_text`；
- 全套回归通过；compileall、schema 校验、前端 vite build 通过（产物已含抠图配置区）。

用法：① 到「基础工作流」页上传抠图工作流（如 `qwen2.1抠图.json`，解析通过后类型显示「图生图」）；
② 「更多功能 → 抠图」打开开关、选它（步数与提示词会自动填好）、保存；③ 发图 + `/抠图`。

## v7.7.12（图片放大支持 SeedVR2 单步采样器型工作流 + 提示词写入点安全网）

**背景**：v7.7.1 只收了「无采样器」的纯放大工作流（TE-Speed VOSR2）。而 SeedVR2 3B
（`LoadImage → 缩放 → VAE编码 → KSampler(steps=1) → VAE解码 → 后处理 → 保存`）**带一个
KSampler**（单步扩散），条件来自 `SeedVR2Conditioning`、链上没有任何文本编码器 —— 它既进不了
放大类，又被出图链路**误收**，而且注记是错的（见下）。

### 1. 放大类旁路放宽：0 ~ 1 个采样器都能收

- 触发条件从「采样器必须 0 个」放宽到「**≤1 个**采样器 **且整条链没有文本编码器** + 有图输入 +
  有保存节点」；同时加了**反向前提**：若采样器的正/负向**确实能定位到可写文本框**，说明它是出图
  工作流（只是类名没命中文本编码器特征），一律交回原逻辑报错，绝不误收；
- 处理链回溯新增**隐式图像流**字段（`samples` / `latent_image` / `pixels` / `resized_images` /
  `input`），于是能**穿过采样器**：`保存 ← 后处理.images ← 解码.samples ← 采样器.latent_image
  ← 编码.pixels ← 预处理.resized_images ← 缩放.input ← 图输入`；
- 有采样器时它被记为「放大执行体」（`apply` / `sampler`），倍率与种子的搜索以它为中心；
  无采样器型行为不变。

### 2. 倍率识别支持 `resize_type.multiplier`

SeedVR2 的倍率在 `ResizeImageMaskNode` 的**带点号**字段 `resize_type.multiplier` 上（= 输出
目标倍率：先按此倍率做 lanczos 放大，再由模型单步复原细化）。改动：

- `_SCALE_FIELD_PREFS` 增补该字段名；倍率搜索范围从「离保存最近的节点」扩到**整条处理链**；
- 加**模式守卫**：只有 `resize_type` 含 `multiplier`（即「按倍率缩放」）时才认这个字段，
  换成「按边长 / 目标尺寸」等模式时不再产生倍率注记（避免写了不生效）。

### 3. 提示词写入点安全网（**修掉一个会写坏工作流的隐患**）

老逻辑在找不到文本编码节点时，会沿「任意第一条上游连线」乱走、并兜底取第一个字符串字段当提示词
写入点。SeedVR2 因此把 `UNETLoader.unet_name`（模型文件名！）当成了正向/负向写入点——
实测出图时会把 `unet_name` 覆盖成 `"lowres"`，ComfyUI 直接报「值不在列表里」；
宽高也会被指到 `VAEEncodeTiled` 并**凭空造出** `width`/`height` 两个不存在的输入。

现在：**资源文件名类字段一律不算文本框**（`unet_name` / `ckpt_name` / `vae_name` / `lora_name` /
`clip_name` / `*_name` / `*_file` / `*_path`…，以及值以 `.safetensors`/`.ckpt`/`.gguf` 等结尾的
字段），定位不到就**明确报错**并提示「纯放大/超分工作流请按放大工作流上传」。

### 验证

- 新增 `tests/test_image_upscale.py` 四组：SeedVR2 解析（穿采样器回溯 + 带点号倍率 + 正向/负向/
  宽高必须为空）、倍率模式守卫、安全网（资源名判失败 + 明确报错 + 正常文本框不受影响）、
  真实入库链路（上传 → 绑定挑中 → 三处注入 → 确认 `unet_name` 与 `VAEEncodeTiled` 没被动过）；
- **A/B 对比**（旧解析器跑 `logs/` 下 9 个真实工作流）：8 个结果**完全一致**（含 mmh1.6 / qwen 系 /
  zit，提示词写入点也没变），仅 SeedVR2 按预期 `img2img → upscale` 且错误的 `unet_name` 写入点消失；
- 全套回归通过（`test_workflow_v7` 14 组、`test_draw_card`、`test_prompt_boost`、`test_prompt_guard`、
  `test_force_draw`、`test_lora_base_filter`、`test_wait_for_result`、`test_size_helpers` 等）。

用法：把 SeedVR2 工作流上传到「基础工作流」页（类型会显示为「放大」），再到「更多功能 → 图片放大」
新建一条目绑定它即可，倍率 / 种子策略 / 尺寸护栏与 VOSR2 完全同一套。

## v7.7.11（图片放大的失败卡副标题改为「图片放大」，不再沿用「图生图」）

`_card_fail_info` 原本是出图链路的复用件，副标题固定拼成「工作流名 · 图生图/文生图」；
图片放大复用它时，卡片上会写成「vosr2 · 图生图」，与放大链路不符（也会让人以为走了重绘）。

- `_card_fail_info` 新增可选参数 `flow`，可覆盖副标题的流程名（**缺省行为不变**，出图链路不受影响）；
- 图片放大的三处失败卡统一传 `flow="{功能名} · 图片放大"`：尺寸护栏拦输入、连 1× 都超上限、
  以及 `_fail` 统一出口（上传失败 / 超时 / 无输出图 / ComfyUI 报错）。

验证：用 `draw_card` 真实渲染三张卡片核对文案——输入超限失败卡、处理中卡（含「护栏降档」胶囊）、
结果卡（含「尺寸护栏」一节）；compileall 与全套回归通过。

## v7.7.10（尺寸护栏档位改按显存命名，默认改成 8G 档）

**背景**：主力卡的显存是 8G，而 v7.7.9 的默认「标准」是按 8~12G 定的（输入 ≤3072，会拦 4K 输入），
对 8G 卡偏松。这版把默认值对准 8G，档位名也直接按显存标注，一眼就能选。

- 档位改为：**`8g`（默认）** / `12g` / `16g` / 不限制 / 自定义；
- **默认档 = 8g**：输入 ≤ 长边 2048px、≤4MP；输出 ≤ 长边 3072px、≤8MP —— 装完即用，不用配；
- **旧档位名自动映射**（v7.7.9 已保存的配置不会跑偏）：`strict → 8g`、`standard → 12g`、`loose → 16g`；
- WebUI 的档位下拉与对照表同步改名（并高亮当前档位），`_conf_schema.json` 的 options/hint 同步。

**8G 档下的实际表现**（护栏自动生效，卡片会写明降档原因）：

| 输入 | 请求 | 结果 |
| --- | --- | --- |
| 832×1216（1MP） | 3× | 3× 会到 2496×3648（超 3072 长边）→ **自动 2×** |
| 1024×1536 | 3× / 4× | 都超 → **自动 2×** |
| 2496×3648 | 4× | 连 1× 都超 → **拒绝**（提示先缩小图片） |
| 3840×2160（4K 照片） | — | **直接拦下**（长边 3840 > 2048），提示缩小图片或换 12g/16g 档 |

> 小提示：8G 卡上把某条功能的「默认倍率」直接设成 2，就不会每次都看到「护栏降档」提示；
> 留着 3 也没问题，护栏会自己降并说明原因。

验证：`tests/test_image_upscale.py` 第 10 组扩成「8g / 12g / 16g + 旧名映射」，用例覆盖各档位下的
放行 / 拦截 / 降档边界（含 8G 档「连 1× 都超 ⇒ 拒绝」的分支）、文案与「允许倍率回落 → 再按尺寸降档」
两层规则不打架；全套回归通过；schema 校验与前端构建通过。

## v7.7.9（图片放大：尺寸护栏 + 自适应倍率，全部带卡片提示）

**需求**：① 传入图太大要拦住；② 按传入尺寸自动限制最大倍率，别把显存打爆；③ 两者都要有卡片提示。

**新增全局配置 `upscale_limits`**（WebUI「更多功能」页顶部「尺寸护栏（全局 · 防爆显存）」）——
显存是机器级别的，所以做成**全局**设置而不必每条功能配一遍；**默认「标准」档，装完即用**：

| 档位 | 输入上限（超过直接拒绝） | 输出上限（决定自适应倍率） |
| --- | --- | --- |
| 严格（8G 显存以下） | 长边 ≤2048px、≤4MP | 长边 ≤3072px、≤8MP |
| **标准（8~12G，默认）** | 长边 ≤3072px、≤9MP | 长边 ≤4096px、≤12MP |
| 宽松（16G 显存以上） | 长边 ≤4096px、≤16MP | 长边 ≤6144px、≤24MP |
| 不限制 | 不限 | 不限 |
| 自定义 | 四个数值自填（0 = 不限制该项） | 同左 |

口径用「长边 + 总像素」：总像素比长边更能反映扩散式放大（VOSR2 / SeedVR2）的显存占用。

**执行顺序**（都在上传之前判断，省掉无谓的读盘与上传）：

1. 先读输入尺寸 → 命中**输入上限**：直接拒绝并发**失败卡**，写明图片尺寸、超了哪一项、当前档位与
   上限，并给出「先把图缩小 / 把档位调高」的建议；卡片信息行同时给出「护栏档位」与「输入上限」；
2. 否则按**输出上限**把倍率往下压（want → want-1 → … → 1）：
   - 发生降档时：**处理中卡片**多两枚胶囊「护栏降档 4×→2×」「输出上限 …」，**结果卡**多一节
     「尺寸护栏」（自动降档 / 输出上限），卡片关闭时的一行文字小结里也会写明；
   - 连 1× 都超上限 → 失败卡说明原因（例：输入 1024×1536 请求 3× → 自动用 2×；
     输入 2496×3648 请求 4× → 只能 1×）；
3. 无 Pillow / 读不到尺寸 → 跳过护栏（不阻断）；档位选「不限制」→ 完全按用户给的倍率走。

日志一条到底：`【放大】 尺寸护栏：输入 1024×1536｜档位 标准（8~12G 显存，默认）（输入 长边 ≤3072px、
总像素 ≤9MP／输出 长边 ≤4096px、总像素 ≤12MP）｜倍率 3×→2×`。

验证：`tests/test_image_upscale.py` 扩到 **10 组**——新增第 10 组「尺寸护栏」：档位解析（默认/非法回落/
大小写/off/自定义，负数与非数字容错）、档位宽严有序、输入拦截（超长边/超像素/恰好达标/尺寸未知）、
自适应降档（不动/降档/降到 1×/连 1× 都不行/off/尺寸未知）、文案，以及「允许倍率回落 → 再按尺寸降档」
两层规则不互相打架。全套回归（workflow_v7 14 组、model_walk、baseworkflow_meta、draw_card、
lora_base_filter、wait_for_result、force_draw、prompt_boost/guard、size_helpers、session_isolation 等）
通过；schema 校验与前端构建通过。

## v7.7.8（修复：图片放大报「图片输入节点写入失败」+ 指令加简称「放大」）

**① 修复 `/图片放大` 报「图片输入节点写入失败」**（v7.7.5 引入的 bug）

- **根因**：`_upscale_base_of()` 解析绑定的放大工作流时用的是 `store.get(id)`，
  而 `WorkflowStore.get()` 默认 `with_json=False` —— **会把 `wf_json` 摘掉**（列表接口省流量
  用的）。于是 `_load_upscale_base()` 拿到的是 `json.loads("{}")` = **空 prompt**；
  `roles` 还在、节点 ID 也找到了，但那个节点在空字典里根本不存在 → `set_image_node()` 返回
  False → 用户看到「放大工作流的图片输入节点写入失败，请检查工作流」。
  按 id 绑定走的那条分支与「按名字/唯一一个」回退分支都受影响（`list_all()` 同样不含 JSON）。
- **修法**：`_upscale_base_of()` 一律带 `with_json=True` 取记录（回退分支再按 id 补一次
  `get(id, with_json=True)`），并在加载后加一道兜底：若工作流 JSON 为空，直接给「记录没有可用
  工作流内容，请重新上传/重解析」的明确提示，不再报成含糊的节点写入失败。

**② 指令新增简称「放大」**

`/放大` ＝ `/图片放大`（别名现为：`放大`、`放大图片`、`图片超分`、`超分`），用法完全一致：
`/放大`、`/放大 3x`、`/放大 vosr2 2x`、`/放大 --倍率 4`。帮助文案与 WebUI「更多功能」页的
用法说明同步更新。

验证：`tests/test_image_upscale.py` 扩到 **9 组** —— 新增「指令别名（含简称 `放大`）+ 参数剥离
（6 组写法）」，并在真实入库链路里加了本次 bug 的回归断言（取回的记录**必须带 `wf_json`**、
拼出的 prompt 里必须有图片节点）；全套回归（workflow_v7 14 组、model_walk、baseworkflow_meta、
draw_card、lora_base_filter、wait_for_result、force_draw、prompt_boost/guard、size_helpers、
session_isolation、character 99 项等）通过。

## v7.7.7（图片放大补齐信息卡片：处理中卡 / 结果卡 / 失败卡，全套与出图一致）

此前 `/图片放大` 只有一行文字「正在放大…」，结果才发一张报表卡，且**不受出图卡片开关约束**。
现在与出图链路完全对齐（**同一套卡片渲染器、同一套开关**：总开关 / 结果卡开关 / 失败卡开关 /
发送范围 / 自动撤回 / `show_prompt`）：

- **提交成功后 → 处理中卡片**（`state="queued"/"drawing"`）：右上角显示「排队 N」（有队列时，
  取自中转站 `X-Queue-Position`，退回本地队列统计）或倍率；参数胶囊含输入尺寸 / 倍率 / 种子 /
  放大工作流，另外带服务器设备、今日已出图、以及「图片放大：<输入文件名>」；
- **完成 → 报表卡**（输入/输出尺寸、倍率、耗时 + 放大功能与工作流两行），并且**纳入卡片开关**：
  卡片关闭或发送范围不含当前会话时，改为一行文字小结，不会出现「关了卡片却还收到卡片」；
- **失败/超时 → 失败卡**（沿用 `_card_or_text`，文案与原因进卡片）；
- 排队记账与出图共用同一套本地队列（提交时登记、结束（含失败/超时）在 `finally` 里移除），
  `/queuestatus` 看到的排队数把放大任务也算进去。

验证：`test_image_upscale` 8 组、`test_workflow_v7` 14 组等全套回归通过；compileall 通过。

## v7.7.6（「更多功能」页两处 UI 修复：添加走功能选择面板 + 弹窗不再占满全屏）

- **「＋ 添加功能」改为先弹「功能选择面板」**：列出可选的功能类型（目前只有「图片放大（超分）」，
  带图标与一句话说明），点选后再进入配置弹窗 —— 这样以后新增功能类型时只需往这个列表里加一项。
- **修复配置弹窗占满整屏**：插件里 `n-modal` 用的是 `preset="card"`，且经 teleport 渲染到
  `<body>`，**组件内的 scoped 样式命中不到它**，所以此前写在视图里的宽度根本没生效。现按仓库
  既有约定，把宽度统一放进 `App.vue` 全局样式：`.feat-modal{width:640px;max-width:92vw}`、
  功能选择面板 `.feat-modal.pick{width:560px}`，移动端一律 92vw；并给弹窗内表单加
  `max-height:62vh` 内部滚动，表单长时不会把整屏撑到顶。
- 顺带：库里只有一个放大工作流时，新增条目会**自动预选**它，少点一次。

验证：前端 `vite build` 通过，产物里确认 `.feat-modal{width:640px;max-width:92vw}`、
`.feat-modal.pick{width:560px}`、`.feat-modal .n-form{max-height:62vh}` 与移动端 92vw 规则
均已注入。

## v7.7.5（「更多功能」改成可添加多条：每条绑定放大工作流 + 独立配置 + 启用/禁用）

**需求**：像「工作流」页那样管理功能——可以添加多条「图片放大」，每条绑定自己的放大基础工作流，
各自配置（倍率/种子/超时），并可单独启用/禁用。

**配置结构**（新顶层键 `features`，`template_list`；旧的单条 `image_upscale` 保留为兼容读取）：

```
features: [
  { __template_key, kind: "upscale", name: "vosr2", enabled: true, base_id: "3",
    default_scale: 3, allowed_scales: "2,3,4", seed_mode: "random", seed_value: 6666, timeout: 300 },
  ...
]
```

- `kind` 为功能类型判别字段（目前只有 `upscale`；以后加新功能类型时在同一个列表里扩展）；
- `base_id` 绑定一个**放大类**基础工作流（必须是解析通过、`roles.kind="upscale"` 的，绑错会明确报错）；
- **向后兼容**：列表为空而旧版 `image_upscale` 对象里有配置时，运行时把它折算成一条（在「更多功能」
  页保存一次即完成迁移），旧版按「工作流名」绑定的写法也仍能匹配到对应基础工作流。

**指令**：`/图片放大 [功能名] [倍率]`

- 不写名字 → 用**第一个启用**的条目；点名支持：功能名 / 条目 key / 绑定的基础工作流 ID·名字·文件名；
- 点名到**已停用**的条目 → 明确提示「已停用，请到「更多功能」页启用」（而不是含糊的「找不到」）；
- 倍率规则、种子策略、超时全部按**该条目自己的配置**走（不在允许列表内 → 回落该条目的默认倍率）。

**WebUI「更多功能」页**：改成列表式（与「工作流」页同一套交互）——卡片展示名称/绑定工作流/
默认倍率/允许倍率/种子/超时，右上角开关直接启用停用，支持「编辑 / 删除 / ↑↓ 排序」（顺序决定
默认用哪条）；新增/编辑弹窗里可下拉选择放大类基础工作流，并对「未绑定 / 绑的不是放大类 /
解析未通过 / 工作流已被删除」给出不同的警示标签；检测到旧版单条配置时会提示一次并预填。

验证：`tests/test_image_upscale.py` 重写扩到 **8 组**（解析 / 防误判 / 参数 15 组写法 / 倍率规则 /
prompt 注入 / **条目列表与点名（含旧版兼容、停用提示、未配置引导）** / **绑定解析（ID·名字·
唯一·绑错类型·失效·无可用）** / 真实入库链路三处注入）；全套回归通过（workflow_v7 14 组、
model_walk 5 组、baseworkflow_meta 2 组、character 99 项、draw_card、lora_base_filter、
wait_for_result、prompt_boost、prompt_guard、force_draw、session_isolation、nai_params、
size_helpers、image_store_today）；schema 校验与前端构建通过。

## v7.7.4（修复：负向共用正向编码的工作流会覆盖正向提示词）

**现象**（在那份 z-image-turbo 工作流上连带发现）：它的负向是
`ConditioningZeroOut(正向 CLIPTextEncode)` —— 这种工作流**没有独立的负向输入**。
解析器会把负向沿链路上溯到**正向那个同一个文本节点与字段**（该图是节点 8 / `text`）。
于是一旦有负向提示词（用户写的 / 工作流里配的固定负向 / LLM 给的），出图时按
「先写正向、再写负向」的顺序注入 → **负向把刚写好的正向覆盖掉**，画面完全不理会用户描述，
而且日志里看不出任何异常（两个写入都成功）。

**修法**：

- 解析器：负向与正向落在**同一写入点**（节点 + 字段都相同）时，给
  `roles["negative"]["shared_with_positive"] = True` 打标（留档、便于前端解释）；
- 出图链路：新增 `_neg_injection_conflicts(wf)` 判定，命中即**跳过负向注入**并打日志
  `【提示词】 该工作流没有独立的负向输入（负向与正向共用同一文本输入）→ 已跳过负向注入，避免覆盖正向提示词`；
  节点或字段不同时（如 Qwen 一体编码器的 `prompt` / `negative_prompt`）照旧注入，行为不变。

验证：`test_workflow_v7` 扩到 **14 组**（新增：ConditioningZeroOut 写法必须打标 / 独立负向不
打标 / 出图侧判定函数的 5 种输入组合）；在真实工作流 `logs/zit-int8-ori (1).json` 上核对
`negative = {node: 8, field: text, shared_with_positive: True}`。全套回归通过。

顺带记录（v7.7.3 已在同一份文件上验证）：它的模型识别已修正为
`UNETLoader(z_image_turbo_int8_convrot.safetensors)`，并**成功关联到底模 z-image-turbo**
（关键字 `z-image / zimage / z_image` 命中文件名里的 `z_image`）。

## v7.7.3（修复：模型被识别成 ModelSamplingAuraFlow / 底模关联不上）

**现象**：基础工作流解析出来的「模型」是 `ModelSamplingAuraFlow`（采样偏移节点），不是真正的
底模；卡片显示「模型未识别」，底模自动关联也匹配不上。

**根因**：`workflow_parser._walk_up_model` 是「沿 model 链上溯，遇到第一个**非 LoRA** 节点就停」。
在 `UNETLoader → ModelSamplingAuraFlow → KSampler` 这类工作流里，采样器的 `model` 输入直接
来自修饰节点，于是它被当成了主模：

- `model_class` 记成 `ModelSamplingAuraFlow`、`model_file` 为空（它没有 unet_name/ckpt_name
  这类字段）→ 底模按文件名匹配自然匹配不上；
- 顺带**该修饰节点上游的 LoRA 全被漏收**，`builtin_loras`（内置 LoRA 保护：不可删、可禁用）
  也随之失效。

**修法**：改为「只要节点还带着 `model` 上游连线就继续穿透」，直到
① 真正的加载器（`_is_base_model_loader`：Checkpoint / UNET 系），或
② 再往上没有 `model` 连线 —— 那它就是链路源头（兼容类名不含 unet/checkpoint 的自定义加载器）。
途经的非 LoRA 节点记进 `roles["model_patch_nodes"]` / `model_patch_class` 留档；出图时会打一行
日志便于核对：`【底模】 工作流「x」途经模型修饰节点 ['11']（ModelSamplingAuraFlow）→ 主模回溯为
UNETLoader（flux1-dev.safetensors）`。自环 / 断链依旧安全（有 seen 集合 + 明确报错，不会死循环）。

**存量记录怎么修**：roles 是按旧解析结果存库的，所以改完解析器还要**在「基础工作流」页对那条
记录点一次「重解析」**——重解析成功后，若它还没关联底模，handler 会顺手补一次底模自动关联，
提示「已自动关联底模 xxx」（关联失败也可以手动选，v7.7.2 已修好保存）。

验证：新增 `tests/test_model_walk.py` 5 组 —— auraflow 场景（本次事故形态）/ 修饰节点与上游
LoRA 双穿透 / 直连加载器与仅 LoRA 链行为不变 / 自定义加载器兜底与自环不死循环 / **存量记录
重解析后恢复正确模型**。全套回归通过（workflow_v7 13 组、image_upscale 7 组、
baseworkflow_meta 2 组、character 99 项、draw_card、lora_base_filter、wait_for_result、
prompt_boost、prompt_guard、force_draw、session_isolation、nai_params、size_helpers 等）。

## v7.7.2（修复：基础工作流「底模」选了保存却仍显示未关联）

**现象**：在「基础工作流」页的编辑弹窗里选好底模 → 保存（提示「已保存」）→ 列表卡片仍然
显示「底模：未关联」，重进弹窗也是未选中的状态。

**根因**：问题不在存储层，而在**中转层的字段白名单**：

- `WorkflowStore.update_meta()` 一直支持 `basemodel_id`（白名单里有）；
- 前端 `saveEdit()` 也确实把 `basemodel_id` 发了上来；
- 但 `webui_api.baseworkflows_meta` 这个 handler 只转发了
  `name / civitai_url / image / description` 四个字段 —— `basemodel_id` 在 handler 里就被
  过滤掉了，存储层根本没收到。于是「保存成功」但底模没写进库；
- 列表卡片上的「底模：xxx」是后端按 `basemodel_id` join 底模库得到的，id 没写进去，
  自然永远显示「未关联」（上传时的自动关联之所以有效，是因为它直接调存储层，
  绕开了这个 handler）。

**修法**：handler 白名单补上 `basemodel_id`，并在 docstring 里写明「必须与存储层可更新
字段保持一致」，避免下次加字段又在中转层被吃掉。

验证：新增 `tests/test_baseworkflow_meta.py` 2 组 ——
① 存储层：五个元数据字段都能写/读，底模能再改回「未关联」，只传未知字段会明确报错
（不是静默成功）；② 契约：用 AST 读出 handler 的白名单元组，与前端 `BaseWorkflowsView.vue`
实际发送的 payload 比对，漏字段即失败（正是本次事故的形态），并校验列表接口回填
`basemodel_name`。全套回归通过。

## v7.7.1（新功能：图片放大——独立纯放大工作流 + 「更多功能」页）

**需求**：把「纯放大 / 超分工作流」（如 TE-Speed VOSR2）做成独立功能——用户带图 + `/图片放大`
就能超分放大，工作流与倍率都可配置。

### 1. 解析器支持「放大类」工作流（新 `kind=upscale`）

- VOSR2 这类工作流**没有采样器、没有提示词**（`LoadImage → 放大节点 → SaveImageExtended`），
  原先被 `parse_workflow` 第一道硬校验直接拒掉（「要求恰好 1 个采样器节点」），根本进不了库；
- 新增旁路解析 `_parse_upscale`：0 采样器时尝试按「纯处理工作流」解析，产出注记
  `kind=upscale`、图输入节点、处理/放大节点、模型加载节点、保存节点、处理链，
  以及**倍率**与**种子**的可写位置；判定很严（必须有图输入 + 保存节点 + **完全没有文本编码器**），
  所以「丢了采样器的出图工作流」不会被误收；连线断开 / 中间没有处理节点 → 针对性报错；
- 倍率识别支持「连线到独立整数节点」：VOSR2 的 `scale` 连的是 `easy int.value`，
  解析器会记到那个节点上（写倍率 = 写它的 `value`）；字面量倍率则就地在放大节点上写。

### 2. 图片放大功能

- 新指令 **`/图片放大 [放大工作流] [倍率]`**（别名：`放大图片` / `图片超分` / `超分`）：
  - **取图**：消息内图片 / 引用消息里的图 / 本插件最近生成的那张（与 `/img2img` 同源兜底）；
  - **工作流**：指令参数 > 配置绑定 > 库里唯一一个放大工作流；支持 ID / 名字 / 文件名包含匹配；
  - **倍率**：`3x` / `x3` / `3倍` / `--倍率 3`（也支持 `--倍数` / `--倍` / `--scale`）/ 纯数字位置参数；
  - **不在允许的倍率里 → 自动回落默认倍率**（防手滑写出 8× 打爆显存）；
- 执行链路与出图**完全独立**：不注入提示词 / 宽高 / LoRA / 采样器，只写「输入图 + 倍率 + 种子」；
  权限总闸（白名单/黑名单）、生图限额、NSFW 护栏、图库归档、配额计数、自动撤回与出图同一套；
- 等待上限用本功能自己的 `timeout`（默认 300 秒，放大比出图慢得多），不套出图那套「单张等待硬上限」；
- 结果发**报表卡**（复用 v7.5.x 的报表渲染器）：输入 / 输出尺寸、倍率、耗时 + 放大工作流；
  卡片画不出来退回一行文字。

### 3. 种子策略（VOSR2 / SeedVR2 属**单步扩散**式复原模型）

种子决定扩散采样的初始噪声：**random**（默认）= 每次随机，同一张图细节会略有差异；
**fixed** = 固定种子，结果完全可复现（便于对比不同倍率 / 参数）。

### 4. WebUI：「功能配置」→「更多功能」页

- 占位页重写为真正的配置页，第一块即**图片放大**：开关 / 默认放大工作流（下拉，只列放大类）/
  默认倍率 / 允许的倍率 / 种子策略与固定值 / 超时；字段文案取自 `_conf_schema.json`，避免两处漂移；
- 库里没有放大类工作流时给出引导（去「基础工作流」页上传）；「基础工作流」页的类型标签新增「放大」；
- 菜单与页面标题改为「更多功能」（PC 侧边栏、移动端抽屉、路由标题同步）；
- 该配置块由「更多功能」页管理，「配置」页不再把它丢进兜底的「其他」分区。

验证：新增 `tests/test_image_upscale.py` 7 组（解析 / 防误判 / 参数 15 组写法 / 倍率规则 /
prompt 注入 / 工作流挑选 / **真实入库链路**）全过；`test_workflow_v7` 13 组等全套回归通过；
compileall、schema 校验、前端 vite build 通过（产物已含新页）。

两点说明：① 图片放大**计入生图限额与图库**（与出图同口径）；② 需先把放大工作流上传到
「基础工作流」库（解析通过后类型显示为「放大」），再到「更多功能」里绑定默认工作流。

## v7.7.0（强制出图：消息前缀标记 `t`，AI 不画就插件补）

**需求**：模型经常「只说不画」（回一句「好，马上画」就结束），而我们的所有闸门都发生在
**工具已经被调用之后**——「一次都没调用」这个方向一直是空白。现在给一个**用户显式声明的强制开关**。

**用法**：消息**行首**加标记（默认 `t`）：
`t发张照片`、`t 一个女孩`、`t 猫耳少女站在雨里`、`t把这张图变成水彩`（带参考图 → 图生图）。
还可以顺带用现有参数语法：`t 真人 一个女孩`（按工作流）、`t nai 1girl`（按平台）、
`t 一个女孩 --lora 薄荷 --w 832 --h 1216`。

**语义是「标记 + 保底」，不是「绕过 LLM 的指令」**（流程仍然是 AI 出图）：

1. **事前**：`comfyui_draw` / `comfyui_img2img` 的说明与 `SKILL.md` 里写明「行首标记 = 必须画出来，
   去掉标记后立即调用工具」→ 支持工具调用的模型**自己就画**（人格化回复、参数选择、多张规划都保留）；
   另外用 `on_llm_request` 给这次请求追加一句「必须调用绘图工具，只回文字算失败」的强指令
   （框架的 `ProviderRequest` **没有 tool_choice**，无法强制选中工具，这一步只能提高概率）。
2. **事后兜底（关键）**：本轮结束（`on_agent_done`）时校验——**这条消息真没画出图** → 插件**自己补画**：
   用去掉标记的消息内容，走完整出图链路（Anima 翻译 / LLM 扩写 / 角色卡锚点 / 外观护栏 / 画质前缀），
   权限与限额和其它入口完全一致（白名单、黑名单、生图限额、NSFW、出图卡片、自动撤回、图库归档）。
   补画前会先说一句（可关），不让图凭空冒出来。

**防误伤**（这是 `t` 这种单字母前缀最大的坑）：
- 必须**行首**，且标记后面**紧跟的不能是英文字母**：`t发张照片` ✅、`t 一个女孩` ✅、
  `thanks` / `the cat is cute` ❌（照常聊天，绝不被强行画图）；标记后没内容 → 不接管；
- **群聊必须 @机器人**（默认开，防路人误触）；私聊不要求（也 @ 不到）；
- 前缀可配置（默认 `t`，可改 `tt` / 画t 等）；整套功能可一键关闭。

**新增配置组「强制出图」**（`force_draw`）：开关 / 前缀 / 群聊需 @ / 事前强指令 /
兜底补画 / 补画前说一句。

验证：新增 `tests/test_force_draw.py` 6 组（配置 / 前缀防误伤 / 群聊 @ 与自定义前缀 /
残留标记剥离 / 标记生命周期（指纹-会话隔离-消费一次-过期）/ **兜底判定**（已出图不补、
没出图才补、开关关闭不补、指纹不符不补））全过；`test_prompt_guard`、`test_prompt_boost`、
`test_session_isolation`、`test_character`(99 项)、`test_workflow_v7`(13 组)、`test_draw_card`、
`test_lora_base_filter`、`test_wait_for_result`、`test_size_helpers`、`test_nai_params`、
`test_image_store_today`、`test_llm_tool_docstrings` 全量回归通过；schema 校验 / compileall / 打包校验通过。

> 顺带修掉一个自己写出来的 bug：标记的内存存储原先用 `self._force_draw_pending`，
> 与同名方法撞车（实例属性会把方法覆盖成 dict，之后调用直接炸）→ 存储改名 `_force_draw_marks`。
> 这条是被新测试当场抓出来的。

## v7.6.2（修复「私聊画过的角色串到群聊」——会话隔离）

**报障**：私聊里画了某个角色 → 到群聊里只说「画张图」（没点名谁）→ 群里出的却是私聊刚画的那个角色。

**根因**：`self._last_event` 是一个**全局单槽**（没有会话维度），后一次绘图事件会把前一次覆盖掉。
而 `llm_draw` 的「参考图兜底」直接读它：`if not event_images and last_ev is not None and last_ev is not event`
——**只看「不是同一个事件对象」，从不比较会话**。于是私聊刚画完那次的图被当成群聊的参考图，
群聊那次被判定成**图生图** → 出的图当然就是私聊那个角色。

**修复**：

- 最近事件改为**按会话存**（`_last_event` + `_last_events[session_id]`），新增
  `_remember_last_event()` / `_last_event_for()`：跨会话一律拒绝，并打日志说明
  （`【取图·隔离】 全局最近事件属于别的会话…已拒绝把它当作兜底来源`）；
- 所有「参考图兜底」路径改用会话安全取法：`llm_draw`（事件回退取图、图生图历史补图）、
  `llm_img2img` 三级兜底、`_extract_images` 的引用兜底、工具路径的 user/群号反推；
- **空会话标识不再塌缩成同一个桶**：拿不到 `session_id` 时不去历史里捞图、不写
  `g_session_i2i_ref`；`g_last_generated` 改为一键到底（有 sid 进 sid 桶，没有才进 `__global__`）；
  `/img2img` 的兜底链**只在没有会话标识时**才读全局桶（原来无论有没有都读，等于给跨会话开洞）；
- **可观测性**：兜底取图日志带上 `sid=`；工具入口 event 无效而退回最近事件时打警告；
  另加一条——本次**没人点名 LoRA**、却因为「工作流默认启用项」带上时，日志点名并给出
  `/loraoff <名字>` 的关掉提示（`/loraon` 是持久的、跨会话生效，"莫名出现某个角色"的另一大来源）。

验证：新增 `tests/test_session_isolation.py` 5 组（同会话可取 / **跨会话必须被拒绝** /
全局槽被覆盖不影响会话桶 / 无 sid 时保守兜底 + 显式放行口 / 会话桶上限）全过；
`test_prompt_guard`、`test_prompt_boost`、`test_character`(99 项)、`test_workflow_v7`(13 组)、
`test_draw_card`、`test_lora_base_filter`、`test_wait_for_result`、`test_size_helpers`、
`test_nai_params`、`test_image_store_today` 全量回归通过；compileall 与打包校验通过。

**如果你再遇到类似「不该出现的角色出现了」**，按这三条日志定位：
①搜 `【取图】`（如出现 `图生图补图兜底（本会话 sid=…）` 说明用了兜底参考图）；
②搜 `【角色卡·注入】`（看命中的卡是不是你要的）；
③搜 `【LoRA】 本次未点名任何 LoRA，沿用「工作流默认启用」的`（多半是 `/loraon` 残留）。

## v7.6.1（修打包漏文件：v7.6.0 的 zip 缺 prompt_guard.py）

**问题**：`build_zip.ps1` 用的是**显式文件清单**，v7.6.0 新增的 `prompt_guard.py` 忘了加进去，
打出来的包缺这个模块（装上去会 import 失败）。**请直接安装 v7.6.1，不要用 v7.6.0 的包。**

**修复**：

- 清单补上 `prompt_guard.py`；
- 打包脚本加**防漏校验**：仓库根下所有 `*.py`（排除下划线开头的临时脚本）必须都在清单里，
  否则直接报错、删掉半成品 zip 并退出——同类事故不会再静默发生。

验证：重新打包并核对 zip 内条目（`prompt_guard.py` 在包内）。

## v7.6.0（提示词丰富化 + 角色保真代码化）

一次把两件看似矛盾的事同时做掉：**让 AI 写的提示词更丰富**，同时**绝不把角色画错**。
思路是把「维度」切开——**外观维度冻结**（只能来自角色卡锚点/用户明说），**非外观维度放开**。

- **新增 `prompt_guard.py`（护栏模块）**：把「禁止补外观」从一句劝告变成可执行代码
  - 外观维度词表：发色 / 瞳色 / 发型 / 兽化 / 体型 / 服装（中英双语，`white hair` 与 `白发` 都认）；
  - 角色/作品 tag 判定：`name \(work\)` 形态 + 角色卡名单命中 → 外观冻结；
  - 冲突剥除：角色卡锚点是权威，同维度不同值的标签剥掉（多人时括号分组整组保护，不误删别的角色）；
  - 扩写护栏：只增不改（必须保留原文全部标签），新增/改写的外观标签一律剥掉；
  - 画质前缀分档：标签系 / pony / NAI / 自然语言系（后者不加）。
- **画质前缀改由插件确定性追加**（`prompt_boost.quality_prefix`，默认开）：按底模风格自动补，
  已有不重复加。此前这条规则只写在 `skills/` 文档里，而 docstring 又让模型「无需读取任何技能文件」
  → 原生链路基本从来没加过质量词（只有第三方插件改写路径硬塞过）。
- **短描述自动扩写**（`prompt_boost.enhance_llm`，默认开）：满足「标签数 ≤ 阈值 + 不含角色/作品 tag +
  标签系底模 + 请求预算充足」时触发一次 LLM 扩写，**只允许补镜头/构图/光影/氛围/场景/材质**；
  产出经护栏校验（丢原文标签就整条放弃、新增外观被剥除），任何失败回退原文。
- **外观冲突剥除接线**（`prompt_boost.guard_appearance`，默认开）：命中角色卡后自动剥掉与锚点冲突的
  外观标签——历史上「角色本是绿发却被补了 white_hair」那类事故从此由代码兜住；
  用户明确要求改外观（「把头发染成粉色」「换成红裙子」「眼睛改成红色」）时自动放行。
- **docstring 新增「★★★细节密度」一节**：7 项维度清单（主体/外观/表情动作/镜头构图/场景环境/光影氛围/材质细节）、
  标签系 15~25 个 Danbooru 标签下限、自然语言系 1~3 句、并强调**这张清单只覆盖非外观维度**；
  同时写明「画质词插件自动加、你不用写」。img2img 的 docstring 同步。
- **补齐两处缺口**：
  1. **平台链路**（NAI / OpenAI 兼容 / 自定义）此前完全跳过画质前缀与角色卡锚点注入（角色保真为零）
     → 现已补上：NAI 走 nai 档前缀，锚点注入 + 外观护栏与 ComfyUI 链路同一套规则；
  2. **多角色剥分组保护**：某个角色拿不到锚点标签时，原先会无条件剥掉模型自己写的分组
     （锚点与模型分组两边全空 = 该角色特征直接丢失）→ 改为保留模型分组、仅追加锚点标签。
- **SKILL.md 收敛（单真源）**：「画质前缀」一节改为「插件已自动加，你不用写」；
  新增「细节密度」一节；角色章节补「不补外观 ≠ 写得干瘪（镜头光影照写）」与「插件已强制校验」。
  配置页新增「提示词丰富化」分区（`GROUP_META`）。

验证：新增 `tests/test_prompt_guard.py`（7 组）与 `tests/test_prompt_boost.py`（4 组）全过；
`test_character` 99 项、`test_workflow_v7` 13 组、`test_draw_card` 7 组、`test_lora_base_filter` 4 组、
`test_wait_for_result` 6 组、`test_size_helpers` 3 组、`test_nai_params`、`test_llm_tool_docstrings`
全部回归通过；compileall / schema 校验 / 前端构建通过。

## v7.5.4（修复「排队等图再也不提示超时」）

**现象**：排队/后端一忙，等图等再久也不再收到「绘图超时」提示（连失败卡都没有）。

**两个根因**（都在等待链路，叠加起来就是"永远不提示"）：

1. **已等时长算错了**：`ComfyUIClient.wait_for_result` 用 `elapsed += interval` 估算，
   只数 sleep，**每次 `/history` 请求本身的耗时完全不计**。后端一忙（每次请求几百毫秒
   至数秒）或连中转站，真实等待 = 睡眠 + N×请求耗时，能远超设定值，看起来就是"不超时"。
   现改为按 `time.monotonic()` 的真实时间判超时，并且**单次轮询请求单独限时**
   （interval×3，最少 5s / 最多 30s）——此前用的是 client 全局超时 150s，
   一个挂死的响应就能把整轮等到框架超时之后。轮询连续失败现在也会打日志
   （第 1/5/20/50… 次），不再静默空转。
2. **等待超时没算"已经花掉的时间"**：`draw_wait_hard_cap` 只掐等待时长，而 LLM 改写/
   翻译、参考图上传、提交这些前置耗时不在其内。LLM 翻译 30s + 等待 100s = 130s >
   AstrBot「工具调用超时」120s → 提示还没发出去，协程就被框架硬取消（静默）。
   现改为**整次请求预算**：等待上限 = min(动态值, 硬上限 − 已耗时 − 8s)，
   预留 8 秒专门用于发送超时提示；预算被前置耗时吃光时也至少等 5 秒，
   保证「有结果 / 没结果」都能给出明确反馈。配置 hint 与日志都写明这层含义
   （日志新增「本次已耗时 Xs，等待超时按预算收紧为 Ys」）。

验证：新增 `tests/test_wait_for_result.py` 6 组（慢后端按真实时间超时 / 单次请求限时 /
命中即返回 / 后端持续报错仍按时超时 / 已有历史不空等 / 预算收紧含预留与下限）全过；
`test_workflow_v7` 13 组、`test_draw_card` 7 组、`test_lora_base_filter` 4 组回归通过；
compileall 与 schema 校验通过。

## v7.5.3（新增/编辑工作流：LoRA 下拉按底模筛选）

- **WebUI 新版工作流编辑器：LoRA 下拉改为按该工作流的底模筛选**（此前把全库 LoRA 都列出来）。
  根因：过滤读的是旧字段 `editForm.base_model`，而新版工作流走 `base_id` 关联基础工作流、
  该字段恒为空 → 过滤条件恒真。现改为「基础工作流的底模名 → 旧版字段」依次取值；
- 底模匹配规则（与后端同一套）：任一侧为空（通用 / 不限）即算可用；否则小写原文相等，
  再去标点后相等 / 前缀 / 包含 —— 「Z-Image Turbo」↔「z-image-turbo」、「Krea 2」↔「krea2」、
  「Anima Pencil XL v5」↔「anima」都能对上，避免写法差异导致漏配；
- LoRA 页新增「只显示匹配底模的 LoRA」开关（默认开）与筛选状态提示
  （`已按底模「X」筛选：6 / 42 个可用`），让「少了一些 LoRA」可见可解释；
  该底模下确实没有匹配项时自动放行全部，不会出现空下拉；关闭筛选时列表里标注每个 LoRA 的底模；
- **顺带修同类 bug**：聊天指令 `/绘图lora` 也是只读 `wf["base_model"]` 判适用性 →
  新版工作流下等于不过滤。现统一走 `_wf_base_model`（新版取基础工作流底模）+ 同一套匹配规则，
  并修掉卡片详情「可用 LoRA」的同款取值。

验证：新增 `tests/test_lora_base_filter.py`（归一化 / 12 组匹配用例 / 底模解析 / 适用性判定）全过；
`test_workflow_v7.py` 13 组、`test_draw_card.py` 7 组回归通过；compileall 与前端构建通过。

## v7.5.2（/绘图排行 也改为报表卡）

- **/绘图排行** 接入报表卡：两块大数字（上榜人数 / 合计出图）+ 前 5 名列表
  （名次 + 名称在左、出图张数右对齐，榜首带强调色圆点高亮），右上显示统计范围；
- 过滤口径不变（真人出图，已排除伴侣插件自动生图），footer 写明口径；
- 同样**卡片优先、文字兜底**：渲染/发送失败自动退回原来的文字排行榜；
- 无人生图时也发卡（「还没有人生图～」），不裸文字。

验证：test_draw_card 第 7 组扩展（排行卡），7 组全过；compileall 通过；样张人工核对。

## v7.5.1（/绘图统计、/绘图状态 改为报表卡）

- `draw_card.py` 新增通用**报表卡**渲染器（`render_report` / `save_report`）：
  与出图卡同源——同一套 9 套主题、随包字体回退链、footer（说明+时间 / 右下品牌）；
  版式：右上范围胶囊 + 大数字块（tiles）+ 分区两列行（左名称右数值，支持绿点/红点状态）；
- **/绘图统计**：三块大数字（累计出图 / 范围出图 / Token 用量）+ 热门工作流列表
  （张数 · 平均速度），右上显示统计范围；
- **/绘图状态**：服务器行（绿点=正常含延迟与队列状态、红点=不可达与原因，仍不暴露名称/IP）
  + 生图限额分区（开关 / 总·时·日 / 管理员豁免 / 今日全群已生图）；
- 两个指令都是**卡片优先、文字兜底**：报表卡渲染/发送失败自动退回原来的文字版
  （文字构建逻辑原样保留），不会没有输出；
- 报表卡走统一「图片发送+自动撤回」入口，同样不会在群里越堆越多。

验证：`tests/test_draw_card.py` 新增第 7 组（统计卡/状态卡/全缺省/9 套主题/落盘）7 组全过；
compileall 与前端构建通过；样张人工核对（浅色统计卡 + 深色状态卡，`design_lab/out/`）。

## v7.5.0（字体查找策略重做：支持 Docker 投放目录 data/fonts/）

Docker 环境下用户把字体放进了 `data/fonts/`（挂载卷、重装不丢），但卡片渲染只找插件
目录和随包字体，用不上。参考 `astrbot_plugin_model_panel` 的投放目录策略重做查找链：

- 新查找顺序：**配置指定 → 用户投放目录（`data_dir/fonts/` → AstrBot 共享
  `data/fonts/`，目录内多个字体按名字提示排序：lxgw / wenkai / 霞鹜 / 圆体 …优先）→
  插件自带 fonts/（老文档位置）→ 随包 woff2 → 系统字体**；
- 每个候选都用 PIL **实际加载验证**——woff2 缺 brotli、文件损坏等情况自动跳过下一个
  （Docker 镜像里很常见），不再"路径存在就当作能用"；
- 探测结果按（配置，数据目录）缓存并打日志：`【出图卡片】 字体: <路径>`，
  找不到时告警并列出全部候选来源；
- 渲染链路把 `data_dir` 一路传到字体探测（`save → render → find_font`）；
- 配置项「字体文件」的说明同步改写。

验证：`tests/test_draw_card.py` 新增第 6 组（data/fonts 优先 / lxgw 名字提示排序 /
配置指定裸文件名 / 空目录回退链 / 带 data_dir 端到端渲染）6 组全过；
compileall 与前端构建通过。

## v7.4.11（「单张等待硬上限」归位到「出图行为」分组）

v7.4.10 新增的 `draw_wait_hard_cap` 忘了登记进 WebUI 配置页的分组表（`GROUP_META`），
掉进了兜底的「其他」分区——和 schema 里的超时配置隔着老远。已加入「出图行为」分组，
排在「每队列任务额外超时」与「出图超时上限」之间（schema 里的顺序本来就是对的，
只是控制台配置页是前端写死的分组清单——`permissions`/`recall` 在 v5.12.9 也栽过一次）。

验证：前端构建通过。

## v7.4.10（排队等待超时被硬掐 100 秒 → 硬上限可配置）

**现象**：出图超时配了 300 秒、额外超时 0、上限 0，但排在队列后面的任务 150 多秒就报
「等待 100 秒仍无结果」。

**原因**：等待循环里写死了 `timeout = min(动态值, 100)`——这个 100 是为了小于 AstrBot
框架的「工具调用超时」（默认 120 秒）：LLM 对话出图走框架的工具调用，等待超过框架值会被
**硬取消工具协程**，打断 bot 的 WS 连接。初衷没错，但写死且无日志，用户配的 300 秒被静默
砍掉，完全无从排查（失败卡上只写「等待 100 秒」）。

**修复**：

- 硬上限改为配置项 **「单张等待硬上限」`draw_wait_hard_cap`**（默认 100 保持兼容，
  0 = 不限制）：最终等待 = min(出图超时 + 队列累加, 出图超时上限, 硬上限)；
- 配置 hint 与 `comfyui_draw` 工具 docstring 都写明配套关系：**LLM 对话出图**必须先把
  AstrBot 的「工具调用超时」调大（插件建议 300 秒），再把本值设为略小于框架值（如 290）；
  纯指令 / 伴侣插件场景可以设 0 不限；
- 等待超时的计算过程现在**打日志**：
  `【队列】 本次等待超时 290s（基础 300s + 排队 1×300s，动态上限 9300s，硬上限 290s）`，
  以后再被掐一眼就知道是被哪一层掐的。

**给你的建议配置**：出图超时 300 → AstrBot「工具调用超时」设 300+ → 本插件「单张等待
硬上限」设 **290**（或 0，若你接受 LLM 出图可能被框架取消的风险）。

验证：`test_workflow_v7`（13 组）等全过；compileall 与前端构建通过；schema 校验通过。

## v7.4.9（结果卡补「格式」+ 平台结果卡瘦身补漏）

- 结果卡新增「**格式**」胶囊：从落盘文件后缀取（SaveImageExtended 的 `output_ext`
  是什么就显示什么，如 `webp` / `png`）；现在结果卡一排是
  `尺寸 / 大小 / 格式 / 耗时`（时间在页脚）；
- **补漏**：v7.4.5 的「平台结果卡瘦身」当时没有保存成功——平台结果卡仍在发
  模型 / 步数 / 引导 / 采样器 / 噪声调度 / 画师串 / 种子一整套参数。这次一并改为
  只报结果（尺寸 / 大小 / 格式 / 耗时），并加上提示词置空。

验证：`test_workflow_v7`（13 组）、`test_draw_card`、`test_image_store_today`、
`test_size_helpers`、`test_nai_params`、`test_llm_tool_docstrings` 全过；
compileall 与前端构建通过。

## v7.4.8（修：绘制中卡片的「采样器 / 调度器」一直不显示）

**原因**：`workflow_builder.get_sampler_defaults()` 只提取 steps / cfg / denoise，
**从来没提取过 `sampler_name` / `scheduler`**——而卡片的这两枚胶囊正是从它取值的，
于是永远为空、永远不显示。纯属漏写，不是工作流的问题。

修复：提取函数补上 `sampler_name` / `scheduler`（字符串字段，空白值不算有值），
卡片、失败卡、图库归档的采样器信息一并受益；`/workflows/sampler` 接口返回值多了两个键
（原有键不变，前端兼容）。

验证：`test_workflow_v7` 新增第 13 组（采样器提取：euler/simple 命中、无采样器节点全 None、
空白字段不算有值），13 组全过；`test_draw_card`、`test_image_store_today`、
`test_size_helpers`、`test_nai_params`、`test_llm_tool_docstrings` 全过；compileall 通过。

## v7.4.7（卡片尺寸永远显示具体数值，不再出现「(默认)」）

- 绘制中 / 失败卡片的「尺寸」不再显示「(默认)」——四层尺寸决策（用户传参 > 比例词 >
  工作流默认 > 兜底 512）必定解析出具体数字，那才是真实会用的尺寸，直接展示；
- 极端情况下（如图生图）拿不到注入值时，用**实际输入尺寸**（参考图 / 工作流 JSON 的
  latent 值，v7.4.4 引入的 `_in_w/_in_h`）兜底；再拿不到才显示「(默认)」（理论不可达）。

验证：`test_workflow_v7`（12 组）全过；compileall 通过。

## v7.4.6（卡片右上角状态改为胶囊徽章，「排队 0」也显示）

- 「排队 N」不再分有无排队：**一直显示**（0 = 空闲），配合 v7.4.3 的「入队后发卡 +
  不再补发文字提示」，卡片上的队列信息就是唯一信息源，不会打架；
- 状态行从裸文字升级为**胶囊徽章**：淡强调底 + 描边，标签用副色、**数字用强调色且稍大**
  （排队 N / 耗时 X 秒通用）——右下角 / 失败原因板同款视觉语言；
- 修一个渲染坑：胶囊与失败原因板的**半透明底**此前直接画在不透明底图上，Pillow 的
  `ImageDraw` 不做 alpha 混合（v7.2.0 踩过的同一个坑），深色客户端下会变成一坨深色；
  改为「独立图层 + alpha_composite」，深浅主题观感一致。

验证：`tests/test_draw_card.py` 5 组全过；compileall 与前端构建通过；
深浅两套主题样张人工核对（`design_lab/out/real_task_teal.png` / `real_task_night.png`）。

## v7.4.5（结果卡瘦身：只报结果 + 修提示词折行只占半宽）

两条反馈：

- **提示词只占左边一半**：`_wrap()` 折行时拿「超采样后的字体度量」直接和「输出像素宽度」比，
  单位差了一倍——实际折行宽度只有一半。已在函数内部把宽度 ×S 换算，提示词 / 失败原因都恢复
  **占满整卡宽度**（长提示词卡从 660px 降回 576px，行数少了近一半）。测试第 5 组加了反向断言：
  最长一行的实际宽度必须接近折行宽度（>60%），这类单位 bug 以后跑测试就能抓到。
- **结果卡不该重复绘制中卡片的内容**：结果卡定位就是替代原来那句
  「出图完成后发送一条包含尺寸/大小/耗时/时间的小报告」——所以现在**只报结果**：
  尺寸 / 大小 / 耗时（时间在页脚），不再带 LoRA、采样参数、提示词（平台链路同理）。
  各司其职：绘制中卡看参数、结果卡看结果、失败卡看原因。
- 配置项「出图完成发结果卡」的说明同步改写。

验证：`tests/test_draw_card.py` 5 组全过（含新加的「折行必须用满宽度」断言）；
`test_workflow_v7`（12 组）、`test_image_store_today`、`test_nai_params`、
`test_llm_tool_docstrings` 全过；compileall 与前端构建通过。

## v7.4.4（图库「输入尺寸 / 放大」适配旧版工作流）

**问题**：大图信息的「输入尺寸」只有新工作流才有，旧版工作流没有。

**原因（不是做不到，是我当时漏了）**：v7.1.0 加这两栏时写的是「本次注入的 w×h」。
新工作流尺寸由基础工作流解析而来、**一定会注入**，所以有值；旧版工作流在几种情况下**不注入宽高**
（`resolution_mode=none`、找不到 latent 节点、图生图尺寸由参考图决定），此时注入值≠真实输入尺寸，
写入无效值等于没有 → 面板按「无数据不显示」处理。

**修复**：

- 新增 `_latent_size_of()`：没注入宽高时，直接读**已加载的工作流 JSON** 里 latent 的
  `width/height`（`EmptyLatentImage` 及其别名、自定义类名兜底、字符串数值都能读），
  这才是真正的输入尺寸；
- 新增 `_images_size_of()`：图生图用**参考图尺寸**（取第一张能读到的）；
- 归档改写「实际输入尺寸」`_in_w/_in_h`（注入值 / JSON 原值 / 参考图尺寸，三选一），
  日志打印取值来源；三项都拿不到就留空（不写假值）；
- 顺带把「**放大**」栏也适配：旧版工作流没有解析注记、`_upscale_note()` 返回空时，
  用「出图尺寸 ÷ 输入尺寸」推算（新增 `_upscale_measured_note()`），文案如实写
  「约 2.00×（按出图/输入尺寸推算）」，**不谎称知道模型名**；尺寸没变大（±2% 内）不显示。

**注意**：本次之前已出图的历史记录仍没有这两列数据（v7.1.0 之前的老图更是如此）——
面板对无数据的记录照旧不显示假值；要看到旧版工作流的输入尺寸，重新出一张即可。

验证：新增 `tests/test_size_helpers.py`（用 ast 从 `main.py` 摘出三个纯函数单独执行：
latent 标准/别名/自定义类名、字符串数值、读不到留空；参考图顺延读取；倍率推算的
2× / 无放大 / ±2% 容差 / 缺值）全过；`test_workflow_v7`（12 组）、`test_draw_card`、
`test_image_store_today`、`test_nai_params`、`test_llm_tool_docstrings` 全过；
compileall 与前端构建通过。

## v7.4.3（出图卡片改为「入队成功后」发送）

原来卡片是**提交前**发的，有两个副作用：右上角「排队 N」只能拿本地队列快照（与中转站实际位置可能不一致，
出现过「卡片写 0、下一条文字说 1」）；提交失败时会先发一张「绘制中」再补失败卡。改为**入队成功后**发：

- 卡片右上角「排队 N」改用真实队列位置（中转站 `X-Queue-Position` 响应头优先，无则本地队列），
  与排队的现实一致；页脚时间也正好是提交时刻（那句「参数以提交时刻为准」名副其实）；
- 无排队时仍不写「排队 0」；
- **提交失败不再先发卡片**：只发一张朱红失败卡（提交异常 / 未返回任务号两种都走失败卡）；
- 文字排队提示仍在，但**只在卡片没发出去时**才发（开关关闭、私聊、渲染失败等），避免重复；
- 平台链路（NAI / OpenAI 兼容 / 自定义）不变：平台是「一次阻塞请求拿图」，没有入队阶段，
  卡片仍发在请求之前、结果卡发在拿到图之后（代码里已注明原因）；
- 配置项说明同步为「入队后（排队中 / 绘制中）」。

验证：`test_draw_card`（5 组）、`test_workflow_v7`（12 组）、`test_image_store_today`、
`test_nai_params`、`test_llm_tool_docstrings` 全过；compileall 与前端构建通过。

## v7.4.2（出图卡片：提示词不再省略）

- 卡片底部提示词改为**完整显示**：按宽度折满所有行，不再截断成两行加省略号
  （超长提示词的卡片会相应变高，卡片高度本来就随内容自适应）；
- 折行函数 `_wrap()` 的 `max_lines=0` 表示不限行；只有「失败原因」这种兜底场景才限行
  （8 行，极端超长才省略号），并让失败原因板**随行数变高**，多行报错能完整看到；
- 配置项 `show_prompt` 的说明同步改为「完整显示、自动折行」。

验证：`tests/test_draw_card.py` 第 5 组改为「提示词完整显示（不省略）+ 失败原因多行」
（断言折行结果不含省略号且拼回原文一字不少、长提示词卡片比短的高、多行失败原因卡更高）全过；
`test_workflow_v7`（12 组）、`test_image_store_today`、`test_nai_params`、
`test_llm_tool_docstrings` 全过；compileall 与前端构建通过。

## v7.4.1（出图卡片：修「结果卡开了不发」+ 今日出图数口径 + 去掉多余排队文案）

四条反馈逐条修：

- **左上不再显示「底模 / 模型」四个字**：kicker 直接显示底模名（ComfyUI）或模型名（平台）；
- **今日出图数口径改为「当天全部用户」**：此前用的是自管计数器（只在本次升级后才开始累计，
  数字偏小）；现在改为查图库，口径与「绘图统计」一致——`source='gen'` 且 `status=0` 且未删除、
  按本地日期；图库不可用时才退回自管计数（新增 `ImageStore.count_today_generated()`）；
- **修「结果卡开了也不发」**：门槛误留成旧开关 `show_draw_report`（默认关），现在改为卡片配置的
  「出图完成发结果卡」`result_enabled`（默认开）。同时补齐日志：
  · `_send_draw_card` 每个「不发」分支都打日志（总开关关 / 结果卡关 / 失败卡关 / 发送范围仅群聊而当前是私聊 /
    渲染失败并提示常见原因）；
  · 结果卡流程加 else 分支，明确记录「为什么没发」（被 NSFW 拦截 / 报告已并入配文 / 开关或范围原因）；
- **去掉提交后那条多余排队文案**：提交前已发卡片时不再发「前面还有 N 个，轮到就给你。⏳」
  ——既重复、又和卡片上的数字打架（卡片是提交前快照、那条提示来自中转站的入队响应）。
  同时「无排队」时卡片右上角不再写「排队 0」，宁可不显示（有排队才写，避免与中转站实际队列对不上）。

验证：新增 `tests/test_image_store_today.py`（全部用户 / 参考图不计 / 内容去重 / 跨天不计）
全过；`test_workflow_v7`（12 组）、`test_draw_card`、`test_nai_params`、`test_llm_tool_docstrings`
全过；compileall 与前端构建通过。

## v7.4.0（旧版工作流一键转新版）

- 「旧版工作流」页每张卡片新增 **转新版** 按钮，页面右上新增 **批量转新版**；
- **转换规则**：用旧条目的「工作流文件名」匹配**基础工作流**（原始文件名 `file_name` → 去扩展名 →
  显示名 `name`，大小写不敏感）；**匹配到才允许转换**——新版工作流必须有 `base_id` 才能解析节点。
  没填文件名 / 没匹配到 / 基础工作流解析未通过，都会**弹窗给出具体原因**（并提示怎么补），
  不会静默失败；
- **转换动作**：写入 `base_id`，条目自然从「旧版工作流」页消失、出现在「工作流」页（前端转换后刷新列表）；
- **封面**：原封面原样保留；原本没有封面时，自动把基础工作流的封面**复制**一份到 `lora_assets/`
  再挂上（复制而不是引用 `bm:` 前缀——大图详情走 `lora/image`，只认 lora_assets）；
- **顺带修「默认封面」**：此前只把基础工作流的封面名写进 `wf.image`（而工作流封面读的是
  `lora_assets/`），点了看着没反应；新增 `workflows/use_base_cover` 由后端复制封面文件后再写入；
- **独立 WebUI 通道**补上 `/workflows/` 前缀分发（此前 standalone 通道下 `workflows/sampler`
  一直是 404），并登记本次新增的两个接口；
- 顺手修：`tests/test_workflow_v7.py` 里存在两段 `if __name__ == "__main__"`（后者覆盖前者），
  实际只跑了前 5 组；已合并为一段。

验证：`test_workflow_v7` 从「只跑 5 组」恢复为 **12 组全过**（新增第 12 组：文件名匹配的
精确 / 去扩展名 / 大小写不敏感 / 显示名兜底 / 未命中返回 None）；`test_draw_card`、
`test_nai_params`、`test_llm_tool_docstrings` 全过；compileall 与前端构建通过。

## v7.3.0（出图卡片重做：9 套主题 + 排队/绘制/完成/失败四态 + 平台自适应）

按讨论定稿落地：底模 / 状态 / 工作流在左上，队列·设备·今日出图数在右上，时间挪到 footer，
右下品牌右对齐；绘制失败也要发卡；出图结果信息由文字改为卡片；工作流名前的圆点居中。

- **新增 `draw_card.py`**（独立渲染模块，纯函数便于单测）：
  - **9 套主题**：teal 青碧（默认）/ night 夜幕（深色）/ graphite 石墨灰 / indigo 靛蓝 /
    violet 紫罗兰 / amber 琥珀橙 / sunset 落日橙 / rose 樱粉 / crimson 朱红；
    **绘制失败与被拦截自动切朱红**，不受配置主题影响；
  - **四态**：排队中 / 绘制中 / 已完成 / 绘制失败（大标题与右上首行随状态变化：排队时「排队 N」、
    完成/失败时「耗时 X 秒」）；
  - **版式**：左上「底模 → 状态大字 → ● 工作流（或平台）」；右上「状态行 / 设备 / 今日已出图 N 张」；
    中部「失败原因板 / LoRA / 参数 / 提示词（最多两行）」；footer「参数以提交时刻为准 · 完整日期时间」
    + 右下品牌（渐变小方块「萌」+ 名字，右对齐且与文字垂直居中）；
  - 工作流名前的小圆点按**文字墨迹中心**对齐（此前是固定像素，看着偏上）；
  - **平台自适应**：第三方平台出图时底模位显示模型名、工作流位显示平台名、右上设备位显示「云端 XX」、
    **LoRA 区整块隐藏**、参数换成平台参数（模型/尺寸/步数/引导/采样器/噪声调度/画师串/种子）；
  - **字体随包**：`assets/fonts/ResourceHanRoundedCN-Medium.woff2`（已在打包清单内），
    缺失时回退插件 `fonts/` 与系统字体，并打日志；
- **今日出图统计**：`data_dir/draw_stats.json` 自管计数，只统计成功发出的图（被拦截的不算），
  跨天自动归零，失败数单独记；卡片右上角展示；
- **main.py 接线（三个时机全部发卡）**：
  - 提交前卡：排队中 / 绘制中，含 LoRA（名称 + 生效权重）与参数胶囊；
  - **结果卡**：出图完成后发结果卡（尺寸/大小/耗时/步数/CFG/采样器/调度器/噪点/放大/种子 + 提示词），
    替代原来的文字小报告；开启结果卡时不再把报告并进图片配文（避免同一信息出现两次），
    卡片画不出来才退回文字小报告；
  - **失败卡**：工作流加载失败、参考图上传失败、提交失败、未返回任务号、等待超时、无图/节点报错、
    配置错误、平台生图失败/无图 —— 全部走失败卡（原因即原来那条文字），渲染失败自动退回文字，
    保证用户一定有反馈；
  - 第三方平台链路：提交前与出图完成也发卡（与 ComfyUI 同构）；
  - 卡片发送走统一的「图片发送 + 自动撤回」入口，卡片不会在群里越堆越多；
  - 删除 v7.2.0 的旧双列渲染器（`_render_draw_card` / `_card_font_path` / `_hex_rgb`）与
    `title` / `gradient_from` / `gradient_to` 配置项（标题改为状态，配色改为主题）；
- **配置项**（`_conf_schema.json` 的 `pre_draw_card`）：启用 / 主题 / 发送范围 / 显示提示词 /
  今日出图数 / 结果卡 / 失败卡 / 品牌名 / 自定义字体（留空即用随包字体）。

验证：新增 `tests/test_draw_card.py`（9 主题等高、四状态、失败强制朱红、平台卡更矮、渲染落盘、
今日统计自增与跨天归零、超长提示词/原因截断）全过；`test_workflow_v7`（11 组）、`test_nai_params`、
`test_llm_tool_docstrings` 全过；compileall 与前端构建通过。

## v7.2.0（新增：生图前「出图信息卡片」，渐变底 + 霞鹜文楷）

新配置分组 **「🎴 出图信息卡片」**（`pre_draw_card`，**默认开启**）：

- **发送时机**：提交给 ComfyUI **之前**（此时参数已全部定稿）；默认**仅群聊**，
  可切「所有会话」。渲染/发送失败只记日志，绝不阻断出图；
- **卡片内容**（有则显示、没有就跳过）：服务器（名字｜设备配置）、队列
  （提交那一刻前面还有几个任务）、工作流（+文生图/图生图）、参考图张数（图生图）、
  LoRA（名称:权重）、尺寸（本次请求 w×h）、放大（解析放大模型名 → `4×（4x-UltraSharp.pth）`）、
  步数 / CFG / 采样器 / 调度器 / 噪点 / 种子；可选显示提示词（截断 160 字）；
- **渲染**：本地 Pillow 画 PNG（不依赖 AstrBot 的 t2i 服务）——对角渐变底 + 圆角 +
  半透明信息面板 + 双列排版，2x 超采样抗锯齿；文字与面板颜色按渐变亮度**自适应**
  （深底白字/深面板，浅底深字/白面板）；
- **字体**：默认 `fonts/LXGWWenKai-Regular.ttf`（正文）+ `LXGWWenKai-Medium.ttf`
  （标题/标签），可在配置里改文件名或填绝对路径；**缺失自动回退系统字体**。
  霞鹜文楷全量版单个约 24MB，**不入 zip、不入库**（已放好并写进 .gitignore），
  换机器时把 ttf 放进插件目录 `fonts/` 即可；
- 卡片渲染产物落在 `data_dir/card_render/`，已纳入既有的定期清理（按 keep_temp_hours）。

**踩到的 Pillow 坑（记录备查）**：`ImageDraw.Draw(im, "RGBA")` **不做 alpha 混合**，
是把半透明像素直接写进画面——深色面板会变成「半透明黑」，在浅色底/客户端白底上显示成
浅灰，配白字直接看不见（第一版实测就是白字消失）。现改为「独立图层 + `alpha_composite`」
真正混合，文字一律用不透明色。

验证：从 `main.py` 摘出渲染相关方法原样执行，用真实字体渲染 3 张卡片并肉眼核对
（深色渐变 780×598 / 含提示词长行 / 浅色渐变深字分支），排版与配色正常；
compileall、schema 校验、前端构建通过。

## v7.1.0（服务器唯一 key 绑定 + 设备配置 + 图库输入尺寸/放大倍率）

**① 服务器：唯一 key 绑定（改名不再断链）**

- 新增条目自动生成唯一 key（`__template_key`），**只读展示、前后端都保证唯一**：
  - WebUI 配置页把 `__template_key` 从可编辑输入框改为只读行（显示 key + 「只读：工作流
    绑定服务器用的就是它，改名不影响」）；新增条目前端直接生成唯一 key
    （此前写死 `"default"`，多条目撞成同一个 key）；
  - 后端初始化补齐逻辑升级：不只补空值，**重复 key 也重新生成**；WebUI 保存兜底同样
    改为生成唯一值（此前也写死 `"default"`）；
- 工作流绑定字段新增 **`server_key`**：下拉 **label = 服务器名字（+设备+（默认））**、
  **value = 唯一 key**；卡片/详情显示的服务器名由 key 反查（旧数据标「旧版绑定」）；
  打开旧工作流时自动把「名字」迁移成 key，重新保存即完成升级；
- 后端 `_resolve_server()`：先按 key 匹配，匹配不到再按**名字**兼容匹配（打日志提示）；
- **默认服务器语义明确**：`enabled` 的说明改为「设为默认服务器」——启用的那台就是默认；
  多台启用时取列表第一台并打警告（v7.1.0 起**不再报错**，此前直接失败）；
- 服务器新增 **`device`**（字符串，如 `RTX 4090D 24G｜i9-13900K｜64G`），仅展示用；
- 本地队列的服务器标识改用唯一 key（改名后队列统计不再断成两份）。

**② 图库：输入尺寸 + 放大倍率**

- `images` 表新增三列 **`in_w` / `in_h` / `upscale`**（建表 DDL、迁移元组、INSERT、UPDATE、
  行转字典五处同步），出图归档时写入：
  - `in_w/in_h` = **请求尺寸**（注入工作流的 w×h；平台链路记为平台请求尺寸）；
  - `upscale` = 放大倍率说明，新增 `_upscale_factor_of_model()` 从放大模型名解析
    （`4x-UltraSharp.pth`→4×、`RealESRGAN_x2plus.pth`→2×），`_upscale_note()` 优先读
    改写后的工作流节点 `model_name`、其次配置值，**`upscale_mode=bypass` 或无放大返回空**，
    **解析不到倍率只给模型名**（不瞎猜）；
- 图库大图详情新增「输入尺寸」「放大」两行；**老图这两列无数据 → 不显示**（不假装有）。

验证：从 `main.py` 源码摘出改动代码原样执行，4 组用例全过（服务器 key/旧名字/不存在/
默认启用/多启用取第一/都没启用；放大倍率 4x·x2·2x·ESRGAN_4x·自定义名→None·空；
展示文案；放大说明的节点优先/配置兜底/bypass 空/无放大空）；compileall、schema 校验、
前端构建通过。

字体（霞鹜文楷）已取回并放到插件根 `fonts/`（Regular + Medium，各约 24MB）：
**不入库、不进 zip**（体积原因），运行时装信息卡片会用；缺失时回退系统字体。
卡片功能在 v7.2.0。

## v7.0.19（修「编辑预设」跳转体验：深链自动展开分组）

反馈：「管理预设」按钮点了只是跳到配置页，还得自己翻找，看不懂它有什么用。

- 按钮改名 **「编辑预设（配置页）↗」**，并改为**深链**：跳转时带
  `?group=尺寸比例预设`，配置页接收后**自动展开该分组并滚动定位**到它
  （ConfigView 新增 `applyDeepLink()`，schema 加载完与 query 变化时都会触发）；
- 「档位 × 比例对照表」弹窗底部也加了同一个「编辑预设」按钮（点了自动关弹窗再跳），
  并在说明里写清：对照表在弹窗里看、要改基准尺寸去配置页那个分组。
- 定位失败（分组因配置项被清空而不存在）时不折腾，静默返回。

验证：前端构建通过。

## v7.0.18（尺寸体系重做：1K 基准矩阵 + 档位缩放 + 工作流档位上限 + 对照表）

**口径（与用户确认）**：档位按**总像素预算**定义，不是长边——
1K≈1.0MP（SDXL 原生）、1.5K≈2.3MP、2K≈4.2MP（默认上限）、4K≈8.3MP（＝UHD 像素量）。
倍率是线性边长倍率：1K×1、1.5K×1.5、2K×2、4K×2.9。
这样「4K」不会变成 4096²＝16.8MP（方形）那种必爆显存的尺寸。

- **比例预设换成 1K 基准矩阵**（`draw_ratio` 默认值 + 一次性迁移）：改用 SDXL 原生训练
  尺寸 —— 方形 1024²、竖版 2:3 **832×1216**、横版 3:2 1216×832、7:9 / 9:7、4:7 / 7:4、
  9:16 640×1536、16:9 1536×640；关键词只放**比例词**（档位由倍率负责）。老用户若预设
  仍是旧内置内容会自动升级（带 `_size_presets_v2` 标记）；自己改过则原样保留并打日志。
- **档位机制（后端内置）**：`_SIZE_TIERS`（倍率）+ `_SIZE_TIER_KEYWORDS`
  （1k/1K/标清、1.5k、2k/2K/高清、4k/4K/超清，英文整词匹配，`4kings`/`12k` 不误命中）；
  `_scale_size_to_tier()` 等比缩放、`_cap_size_to_tier()` 按像素预算降级、
  全部对齐 16 的倍数（降级后按 16 递减保证不超预算）。
- **尺寸决策四层（顺序固定）**：
  ① 输入侧：用户显式传参 > 用户原话比例词/档位词 > 工作流默认宽高；
  ② **禁止改变尺寸（lock_size）**：非图生图时恒用工作流默认宽高，忽略①；
  ③ **最高支持档位**（新增 `max_size_tier`，默认 2K）：超预算等比降级，不放大；
  ④ **最大宽/高**（max_width/max_height）：最后硬裁剪。
  【宽高】日志完整输出每一层来源，排查不用再猜。
- **配置/UI**：工作流新增「最高支持尺寸档位」下拉（尺寸页）；尺寸页新增
  「档位 × 比例对照表」弹窗（比例 × 1K/1.5K/2K/4K 的实际像素，数据来自后端
  `_size_tier_table()`，新路由 `/size_tiers`）；配置页「尺寸比例预设」分组 hint 重写。
- **LLM 侧**：工具说明明确「用户说档位词（1K/2K/4K/标清/高清/超清）时不要传 width/height」，
  交给插件按档位缩放（自己填像素会绕过档位逻辑与上限）。

验证：从 `main.py` 源码摘出档位机制整块原样执行，5 组用例全过——
档位词识别（含 `4kings`/`12k` 不误命中）、832×1216 在四档的缩放（1K/1.5K/2K/4K）、
上限裁剪（2K 预算 4.19MP、1K 降级、4K 请求降为 1696×2464 且比例一致、非法档位按默认）、
16 对齐、对照表（方形 1K→4K：1024²/1536²/2048²/2976²；竖版 2:3：832×1216→2416×3520）；
compileall 与前端构建通过。

## v7.0.17（修复尺寸被比例预设悄悄改写 + 尺寸预设接进工作流表单）

**问题一：说「用默认尺寸」却没按工作流配置的尺寸**

根因：`_ratio_src = positive or ""`——尺寸比例（draw_ratio）的关键词匹配扫的是
**LLM 生成的画面描述**，而内置 keyword 里含 `portrait` / `square` / `wide` /
`landscape` / `vertical` 这些英文词。自然语言系底模（Qwen/FLUX 等）写一句
"portrait of a girl" 就会命中「竖版 3:4」，把工作流默认尺寸 816×1216 换成 864×1152，
用户完全看不出是谁改的（日志只写「比例预设（关键词命中，覆盖工作流默认）」）。

修复（`main.py`）：

- 新增 `_ratio_source_text()`：比例匹配文本改为**用户自己说的话**（`event.message_str`），
  取不到才退回画面描述；
- 新增 `_RATIO_SKIP_RE`：用户说「默认尺寸 / 按工作流默认 / 用默认」时**完全跳过**比例预设；
- 英文关键词改为**整词**匹配（`portrait` 不再命中 `portraiture`、`wide` 不命中 `widespread`）；
- 【宽高】诊断日志补充「比例匹配文本来源 + 命中文本片段」，下次一眼看出是谁改的尺寸。

**问题二：老的比例预设「找不到、没被用起来」**

- 预设一直都在（配置页 → 现在是独立分组）：本版把 `draw_ratio` 从「默认工作流」里
  拆出来，新增独立配置分组 **「尺寸比例预设」**（📐），不再藏在默认工作流里；
- 工作流编辑弹窗「尺寸」页新增 **「尺寸预设（来自配置页）」下拉**：选中就把该档位的
  宽高填进默认宽高（可再手改），右侧「管理预设 ↗」直接跳配置页；
  内置档位：方形 1:1（1024²）、竖版 3:4（864×1152）、竖版 2:3、竖版 9:16、
  横版 4:3 / 3:2 / 16:9、长图 1:2 等。

验证：从 `main.py` 源码摘出改动函数原样执行，7 个用例全过——用户原话命中「竖版」正常；
「用默认尺寸 / 按工作流默认」不触发；`portrait`/`wide` 整词命中而 `portraiture`/
`widespread` 不命中；显式传参优先；停用档位不参与；匹配文本来源用户原话优先；
复现案（用户说「画一张写真」+ LLM 写 "portrait of a girl"）不再改尺寸。
`main.py` compileall 与前端构建通过。

## v7.0.16（修复：底模的「提示词风格 / 优先语种」没传给 LLM）

现象：底模库里配了「提示词风格=自然语言、优先语种=中文」，LLM 出词还是英文 Danbooru
标签写法——等于配置没生效。

根因：这两个字段只在**出图时**被读（`_load_from_base` 里换算成 `is_anima` 决定要不要
翻译），**从未进入 LLM 上下文**。LLM 看到的工具说明里，「提示词规范」是按模型家族名
（anima/illustrious/pony/qwen…）硬编码的一份清单，跟底模库配置无关，所以它只会按名字猜。

修复：

- 新增 `_basemodel_of_workflow()`：新版按 `base_id → 基础工作流 → basemodel_id` 取底模，
  旧版按 `base_model` 名称/文件名在底模库匹配（大小写无关；取数异常返回 None 不抛）；
- `comfyui_workflows` 列表每条工作流新增两行：
  `· 提示词风格：自然语言（可掺杂标签）/ Danbooru 标签｜优先语种：中文/英文（底模 X）`
  与 `· 底模提示词规范：<底模 description>`；列表顶部加一句总纲（写 prompt 前先看风格/语种）；
- `comfyui_draw` 工具说明的「提示词规范」章节加最高优先级规则：**先按列表标注的
  风格/语种**（自然语言→按优先语种写整句、不写标签与质量词；Danbooru→英文标签），
  未标注时才回落到原家族规则；
- 工具 docstring 同步说明新标记含义。

验证：从 `main.py` 源码摘出该函数原样执行，7 个用例全过——新版 base_id 取到底模、
未关联底模返回 None、旧版按文件名/名称（大小写无关）匹配、匹配不到返回 None、
取数异常不抛、列表文案确实带出「风格｜语种」；`main.py` compileall 通过。

已知边界：本版只是让 LLM **知道**该用哪种风格/语言；插件不会把 LLM 写出的中文整句
自动翻译成英文（只有标签系工作流会做中文→标签翻译），所以 LLM 遵守与否决定最终效果。

## v7.0.15（新版卡片「默认封面」+ 无封面也能看详情）

两条反馈：新版工作流的封面按钮叫「抓封面」不合适；没有封面时点不开详情。

- **按钮语义修正**：新版卡片按钮由「抓封面」改为 **「默认封面」**——点击弹出确认框，
  说明「将使用基础工作流『X』的封面图（同一张图复用，不额外占空间；基础工作流以后
  换封面不会自动同步，可再点一次同步）」，确认后写入本工作流封面。
  基础工作流没封面 / 未关联 / 已是该封面时分别给出对应提示。旧版卡片仍是「抓封面」
  （按 C 站链接抓取，行为不变）。
- **无封面可查看详情**：`openImage` 不再拦截空封面；`ItemViewer` 增加「暂无封面」
  占位态（此前无图时会一直显示「封面加载中…」），右侧字段照常展示；
  卡片上的「无封面」占位加了一行「点击查看详情」提示。
- 顺带把详情字段按版本区分：新版显示类型/基础工作流/底模/服务器/状态/描述/默认尺寸/
  预设 LoRA/封面文件，旧版保持原字段；C 站链接对新版取基础工作流的。

验证：前端构建通过。

## v7.0.14（工作流编辑弹窗：页签内容区固定高度，切换不再跳动）

现象：切页签时弹窗高度跟着内容变，点一次跳一次，体验差。

修复：给 `n-tabs` 的内容区设固定高度并内部滚动——
`height: clamp(320px, 50vh, 560px); overflow-y: auto`（右侧留 8px 防滚动条压住控件）。
内容多的页签（采样器/LoRA）在页签内滚动，内容少的页签（保存/尺寸）留白，
弹窗整体高度恒定，底部按钮不再位移。

验证：前端构建通过。

## v7.0.13（修复：采样器/调度器/放大模型下拉「未选」显示空白却带清除叉叉）

现象（用户实测）：采样器、调度器两项看起来「不是空的」——输入框里没有文字，
但鼠标悬浮会冒出清除（×）图标，容易误以为填了值。

根因：这三个下拉是 `filterable + tag + clearable`，表单装载时用
`w.ov_sampler || ""` 给了**空字符串**。naive-ui 把 `""` 视为一个已选值
（于是显示空白值 + 清除按钮），而不是「未选」；`null` 才是未选
（显示占位符「留空 = 跟随基础工作流」、不出现清除图标）。

修复：

- `loadForm`：`ov_sampler` / `ov_scheduler` / `upscale_model_name` 空值改用 `null`
  （保存格式、放大模式、清理显存的下拉本来就有「跟随基础工作流」选项，值就是 `""`，保持不变）；
- `resetSampler()` / `resetUpscale()` 同步改成置 `null`，避免「恢复默认」后复发；
- 保存链路无需改动：后端一律 `(wf.get(x) or "")` 读取，`null` 与 `""` 等价。

验证：前端构建通过。

## v7.0.12（工作流编辑弹窗整体按配置类型分页）

v7.0.11 只把「语义覆盖」那一小块做了分页，其余配置项仍是长表单，不符合预期。
本版将**整个弹窗**重排为按配置类型分页：

| 页签 | 内容 |
| --- | --- |
| 基础信息 | 名称、绑定服务器、描述、底模与类型（只读）、启用、封面 |
| 提示词 | 锁定提示词、固定正向/负向提示词、LLM 注入说明 |
| 尺寸 | 默认宽高（自动带入基础图值 + 恢复默认）、最大宽高、禁止改变默认宽高 |
| 采样器 | 固定种子、步数、CFG、采样器、调度器、噪点（每项下方显示基础工作流跟随值） |
| 放大与清理 | 放大模式、放大模型（下拉，含数据源入口）、清理显存 |
| 保存 | 保存格式、保存质量（节点不支持时提示将替换为 SaveImageExtended） |
| LoRA | 基础工作流内置 LoRA（不可删、可禁用）+ 附加 LoRA（已添加置灰去重） |

- 「基础工作流」选择框始终在页签上方（不选则不出页签，只显示提示）；
- 旧版工作流仍用原线性表单（冻结，字段一个不少，只是把内置 LoRA 一并列进去了）；
- 弹窗宽度保持 960px。

验证：前端构建通过。

## v7.0.11（默认宽高跟随基础工作流 + 编辑弹窗加宽并分页）

两条反馈：默认宽高应取基础工作流解析值（实测停在 512×512）；配置弹窗太高太长。

**1. 默认宽高跟随基础工作流**

- 根因：新版表单装载时 `default_width: w.default_width ?? 512`——新建/未配置时
  预填 512，前端一保存就成了「真实默认值」，出图恒 512×512；
- 前端：新版工作流不再兜底 512（留空=跟随）；选定基础工作流时用解析出的
  latent 宽高**自动回填**，且能纠正历史 512 脏值（有「用户手动改过」标记，
  改过就不覆盖）；「↺ 恢复默认」会清掉标记并重新回填；
- 后端兜底（`_load_from_base`）：配置里宽高为空/0 时用基础图解析尺寸；
  已是 512×512 而基础图另有尺寸时按基础图纠正并打日志，老配置无需手工重存。

**2. 编辑弹窗加宽 + 语义区分页**

- 弹窗宽度 960px（max-width 96vw）；
- 语义覆盖区改为 **Tabs**：`采样器`（种子/步数/CFG/采样器/调度器/噪点）、
  `放大`（模式/模型）、`清理显存 / 保存`（清理/格式/质量），各自的
  「↺ 恢复默认」按钮跟随所在页；LLM 注入说明与基础内置 LoRA 保持常显。

验证：`test_workflow_v7` 11 组全过；`main.py` compileall、前端构建通过。

## v7.0.10（工作流表单：基础工作流默认值改为逐项展示）

v7.0.9 把基础工作流的默认值汇总成顶部一行，实际用起来要来回对照，效果不好。
本版改为**在对应表单项下方逐项展示**：

- 去掉顶部「基础工作流当前值：…」汇总行与对应的 baseHint 计算；
- 每个表单项下方新增一行「基础工作流：X」，与输入框一一对应：
  固定种子（未设=随机）、步数、CFG、采样器、调度器、噪点 denoise、
  放大模式（无放大链时提示「启用后将运行时注入放大节点」）、放大模型、
  清理显存（无节点时提示「启用后将运行时注入」）、保存格式/质量
  （保存节点不支持时提示「配置后将替换为 SaveImageExtended」）、
  默认宽度/高度（宽高由连线控制时如实说明）、最大宽高（说明这是插件侧限制、非节点参数）；
- 提示行改为**独占一行**（`.form-grid` 内 form-item 允许换行、提示 `flex-basis:100%`），
  不再挤在输入框右侧；「↺ 恢复默认」按钮与 v7.0.9 一致保持不变。

验证：前端构建通过。

## v7.0.9（新版工作流表单重排 + 配置项新增「放大模型」）

需求三条：基础工作流选择置顶且不选不能继续；选完之后要有默认值参照与恢复默认；
放大模型改成下拉（数据源放配置项，按截图预设）。

- **基础工作流置顶 + 门禁**：新版编辑弹窗第一项就是「基础工作流（第一步：不选无法继续）」，
  未选择时只显示选择框与提示，其余配置项**整块隐藏**（旧版页面不受影响）。
- **默认值参照 + 恢复默认**（取舍说明）：**不自动填充语义覆盖项**——那会破坏
  「留空 = 跟随基础工作流」的语义（填了就算覆盖）。改为：
  - 语义区顶部一行汇总「基础工作流当前值：步数 10｜CFG 1｜采样器 euler｜宽高 816×1216｜放大 跟随（4x-ClearRealityV1）｜清理显存 跟随｜保存 .webp / 质量 99」；
  - 每个输入框的占位符显示对应跟随值（如「跟随：25」）；噪点在文生图上**只读**并提示「文生图固定为 1」；
  - 每组配「↺ 恢复默认」按钮：采样器组清空种子/步数/CFG/采样器/调度器/噪点覆盖，
    放大组清空模式与模型，清理组、保存组同理，宽高组回填基础工作流的默认宽高并清空限制与锁定；
  - 例外：**默认宽高会直接回填**（业务参数、非跟随语义），选定基础工作流时自动带入解析出的尺寸。
- **配置项新增「放大模型」**（`option_store.py`，data_dir/option.db，按 kind 分表存放，
  以后采样器/调度器清单也能放这里）：预设 16 个常见模型（2x-AnimeSharpV2 系列、
  2x-AnimeSharpV4 RCAN/RCAN-PU、RealESRGAN x2plus/x4plus/x4plus_anime_6B、
  4x-UltraSharp/V2、4x-AnimeSharp、4x-ClearRealityV1、4x_foolhardy_Remacri、
  4x_NickelbackFS、4x_NMKD-Siax、ESRGAN_4x），可增删改查、可停用、可「补充预设」；
- 工作流编辑弹窗的「放大模型」改为**下拉**（数据源=配置项，可搜索、可手输自定义、
  自动并入基础工作流当前模型），配套 `↺ 恢复默认`。

验证：新增测试第 11 组（配置项预设条数、增删改查、同名去重、停用过滤、非空库不重复播种、
补齐只补缺），共 11 组全过；compileall 与前端构建通过。

## v7.0.8（基础工作流：修编辑弹窗空名称 + 详情表格 + 拖拽封面 + 旧版目录导入）

三条需求 + 一个 bug：

1. **编辑弹窗「名称」是空的（bug）**：`editForm` 从普通对象改成 `ref` 后，
   脚本里仍在用 `editForm.name = ...` 赋值（应为 `editForm.value.name`）——
   写在了 ref 外壳上，模板读的是内层对象，于是永远显示空、保存也拿不到值。
   已全部改为 `.value` 读写。
2. **新增「详情」**（列表按钮 + 弹窗，宽版）：上半部是元信息表——名称、原始文件、
   入库文件、**文件目录**、**完整路径**、sha256、节点数、解析状态、**创建/更新时间**；
   下半部是**节点表格**：ID / 节点名称（`_meta.title`）/ 类型（class_type）/
   输入项概览（连线写作 `model → 13[0]`，字面量截断展示）。
   后端新增 `baseworkflows/nodes` 与解析器 `list_nodes()`。
3. **封面支持直接拖拽**：基础工作流卡片封面现在接受拖图（与工作流页一致），
   拖入即上传并保存；点击封面仍打开封面编辑器（拖拽/直链/上传三合一）。
4. **新增「📂 从旧版目录导入」**：列出插件 `workflow/` 目录下的 JSON（文件名/大小/
   修改时间/是否已入库），可单个「解析入库」或「全部导入未入库的」；
   导入会把**原始文件复制到新目录** `workflow_uploads/`（旧文件不动）并解析入库，
   顺带按匹配关键字关联底模。后端新增 `legacyworkflows` 列表与
   `legacyworkflows/import` 导入路由（双通道均支持）。

验证：新增测试第 10 组（节点清单），共 10 组全过；compileall 与前端构建通过。

## v7.0.7（修复：配置项 / 基础工作流的弹窗没限宽，宽屏上贴边铺满）

现象（用户反馈）：新增的「配置项」「基础工作流」两个页面，编辑弹窗贴着屏幕边缘、
铺满整屏，很难看。

根因：n-modal 经 teleport 渲染到 `<body>`，组件内 scoped 样式**无法命中**，
所以弹窗宽度统一写在 App.vue 的全局样式里（`.lora-modal` / `.wf-modal`）。
v7.0.0 新增「底模库/配置项」与「基础工作流」两个弹窗时用了新类名
（`bm-modal` / `bw-modal`），却**忘了把类名加进全局样式**——于是这两个弹窗没有
任何宽度约束，退回 naive-ui 默认（贴边铺满）；表单过高时也没有内部滚动。

修复（App.vue 全局样式）：

- 补齐 `.bm-modal { width: 640px }`、`.bw-modal { width: 680px }`（均带 `max-width: 92vw`）；
- 顺带把工作流弹窗从 720px 放宽到 760px（v7 起字段变多）；
- 统一补「弹窗内表单超高时内部滚动」（`max-height: 62vh`）——同样因为 teleport，
  组件里写的 `.edit-form { max-height }` 一直没生效；
- 移动端（≤768px）统一 92vw / 56vh。

验证：前端构建通过；弹窗宽度与滚动由全局样式统一控制，不再依赖组件 scoped。

## v7.0.6（新版工作流表单收尾：去掉残留老字段，服务器下拉、底模/类型/C站只读）

问题（用户实测）：新版工作流的编辑弹窗里仍留着旧版字段——绑定服务器是文本框、
工作流文件名、Anima 开关、可编辑的底模下拉与 C 站链接，与之前定的方案不符。

改动：

- **绑定服务器改为下拉**：选项来自插件配置的服务器列表（`comfyui_servers`），
  可留空用默认服务器，不再手打服务器名；
- **新版只留约定字段**，以下字段**仅旧版页面可见/可编辑**：别名、底模（下拉）、
  工作流文件名、Anima 开关、C 站链接、节点配置、采样器参数、工作流 JSON；
- **新版新增「描述」**（替代旧版别名）：只作备注展示与 LLM 选择参考；
  后端 `_alias_workflow_name` 对引用基础工作流的新版条目**跳过别名匹配**——
  按名称查询，避免旧版别名把 LLM 带偏（旧版条目行为不变）；
- **底模 / 类型 / C 站链接在新版为只读展示**：底模与类型来自基础工作流的解析注记
  （底模名来自「配置项」页关联），C 站链接显示基础工作流里配置的那条（可点击跳转）；
  封面仍可自行上传/抓取更换；
- **底模配置驱动提示词行为**：新版出图时不再看工作流上的写死开关，
  而是读关联底模的「提示词风格 / danbooru 适配」来决定是否走标签系翻译
  （日志会打印 `【底模】 xxx｜风格=｜danbooru适配=｜优先语种= → 标签系翻译=开/关`）；
- 「comfyui_workflows」LLM 工具清单附上**描述**与**用法说明**（名称仍是唯一匹配键）。

验证：compileall 通过、schema JSON 合法、前端构建通过。

## v7.0.5（内置默认底模 + 底模选项全面动态化）

需求：底模库不该是空白的，应自带常见开源模型族；且工作流/LoRA 里的底模下拉
也要跟着动态走（老代码里写死的 anima / z-image-turbo / krea2 / illustrious 已不够，
还要补 Qwen Image 2.1、boogu 等）。

- **内置 11 条默认底模**（首次初始化空库时写入；非空库不重复播种，删掉后可用
  「补充默认底模」一键补齐，只补缺不覆盖）：anima、illustrious、NoobAI、Pony、
  z-image-turbo、krea2、FLUX、Qwen Image 2.1、boogu（编辑/加字）、SDXL、SD 1.5。
  每条都预置了**匹配关键字**（如 qwen → `qwen、qwen_image`；z-image-turbo →
  `z-image、zimage、z_image`）、**提示词风格**（标签系 / 自然语言系）、
  **支持语言 + 优先语种**（如 z-image-turbo 与 Qwen 优先中文）、danbooru 适配与描述；
- **「配置项」页**新增「↻ 补充默认底模」按钮（`basemodels/reseed`）；
- **底模下拉全部动态化**：
  - 「工作流」编辑弹窗的底模选项改为读底模库（并合并旧条目里已有的历史值，保证老值可选）；
  - 「LoRA」页底模筛选由写死的单选按钮改为可搜索下拉（含各底模计数），编辑选项同源动态；
    存量归一化改为「按动态名单大小写不敏感匹配，未知值保留」——不再把 qwen/boogu 等
    新底模当成非法值清空；
- WebUI `BASE_MODEL_WHITELIST`（C 站抓取的 baseModel 归一化）扩充到 12 个常见族。

验证：新增测试第 9 组（默认播种条数与关键项、按模型文件名关联 anima/Qwen/boogu、
非空库不重复播种、reseed 只补缺），共 9 组全过；前端构建通过。

## v7.0.4（出图工作流页面拆分：新版（v7）/ 旧版）

需求：新版工作流（引用基础工作流）要有独立页面，旧版条目原地保留、后续逐步淘汰；
以后新增与编辑只走新版页面。

调整：

- **「工作流」页 = 新版**：只列 `base_id` 非空的新版条目；新增时**必须选择基础工作流**
  （未选直接拦下并提示）；配置项只有业务语义——名称/服务器/固定提示词/宽高（默认、
  最大限制、锁定）/采样器覆盖/放大/清理显存/保存格式/LLM 注入说明/LoRA；
  **节点配置、宽高注入范围、采样器文件读取、工作流 JSON 等旧版实现细节一律隐藏**；
- **新增「旧版工作流」页**（菜单 + 路由 `/workflows-legacy`）：只列未引用基础工作流的
  旧条目；顶部横幅提示「不再变动、建议迁移后删除」；不提供新增（点按钮直接跳新版页）；
  编辑时保留完整旧版字段（节点 ID、工作流文件、采样器参数等），行为与旧版一致；
- 两页共用同一组件（`legacy` prop 切换），列表计数/星标/搜索均按当前页范围统计。

验证：前端构建通过；出图运行时不受影响（两页只影响配置管理入口）。

## v7.0.3（修复基础工作流页 500 + 底模语义修正为「模型族」+ 页面更名为「配置项」）

现象（用户实测两条）：

1. 打开基础工作流页面报 500：`读取基础工作流库失败: No module named 'workflow_store'`；
2. 底模语义搞错了——底模指的是**开源绘图模型族**（anima / krea2 / z-image-turbo /
   qwen image 2.1 / boogu 等，此前写死在代码里），不是具体某个 .safetensors 文件。

根因与修复：

- **500 根因**：`workflow_store.py` 里用了**绝对导入** `from workflow_parser import ...`。
  AstrBot 以 `astrbot_plugin_comfyui_anima.workflow_store` 形式加载插件，顶层名
  `workflow_parser` 不在 sys.path 上 → 内层 ImportError 被 webui_api 的兜底导入
  再包一层，最终报成「No module named 'workflow_store'」，把真正的错误盖住了。
  现改为相对导入优先、绝对导入兜底（`workflow_store` 同款写法）。
  新增回归测试第 7 组：以包形式导入三个新模块，重现并防住该问题。
- **底模语义修正**：底模条目字段 `file_name`（模型文件名）改为 **`keywords` 匹配关键字**
  （如 qwen → `qwen、qwen_image`；anima → `anima`），用于与基础工作流解析出的
  **模型文件名 / 类名**自动关联（大小写不敏感、子串匹配，多命中取关键字最长者）；
  解析器新增输出 `roles.model_file`（unet_name/ckpt_name 等）；上传基础工作流时
  按关键字自动关联底模并写 `basemodel_id`，编辑弹窗可手动改（下拉来自配置项页）。
- **页面更名**：「底模库」→ **「配置项」**（路由 `/basemodels` → `/options`，
  文件 `BaseModelsView.vue` → `OptionsView.vue`，菜单/标题同步）。该页作为动态配置
  集合，当前含「底模」分区；后续动态项（采样器、调度器等）同样放这里（暂未加）。
  接口路径保持 `basemodels/*` 不变（前端封面/上传链路复用）。

验证：新增测试第 8 组（底模关键字匹配：最长优先、未命中返回 None、同名去重）；
共 8 组全过，compileall 通过，前端构建通过。

## v7.0.2（新功能：工作流级最大宽高限制与「禁止改变默认宽高」开关）

需求：出图尺寸要有上限兜底（防止用户/比例预设算出超大图浪费显存），以及
某些工作流（如固定构图的模板）尺寸必须锁死。

新增两个工作流配置项（WebUI 编辑弹窗「默认宽高」旁）：

- **允许的最大宽度 / 最大高度**（留空=不限制，默认空）：最终宽高（用户传参、
  比例预设或默认值）超过上限时**按比例等比缩小**并对齐 8 的倍数（最小 64），
  不裁剪构图只缩尺寸；
- **禁止改变默认宽高**（开关，默认关）：开启后忽略用户显式传参与比例关键词，
  恒用工作流默认宽高。

两者均只作用于文生图（图生图尺寸由参考图决定，本就不注入宽高）；开启顺序：
先按 lock_size 决策，再套 max 限制。基础工作流模式（base_id）同样生效
（配置写在出图工作流上，随注水副本进入运行时）。

验证：compileall 通过、schema JSON 合法、前端构建通过。

## v7.0.1（修复：带 alpha 通道的放大工作流解析与绕过）

现象（qwen2.1-int8-ragb-scale 工作流实测）：放大模型前加了
`SplitImageWithAlpha → ImageUpscaleWithModel → JoinImageWithAlpha`
（图带 alpha 通道时，放大前分离 alpha、放大后合并回来，避免 RealESRGAN 吃掉透明度）。

- **解析**：原本就能通过（放大 loader/apply、清理节点、保存节点均正确识别）；
- **绕过放大**：原实现把保存节点改接到放大节点的 image 上游——在这个链里那是
  Split 的 RGB 输出（**丢 alpha**），且删除放大两节点后 Join 的 image 输入悬空，
  ComfyUI 校验直接报错。

修复：

- 解析器溯源时记录**整条链路**（`upscale.chain_nodes`，含 Split/Join/清理等途经节点）
  与**图像源**（`upscale.image_source`，如 VAEDecode）；
- `bypass_upscale` 改为整链安全删除：保存节点改接回图像源（**保留 alpha**），
  链上节点（Split/Join/放大/loader/清理）全部删除；删除前校验链上节点没有被
  链外其它节点消费，有则保守放弃（仅告警不改写），杜绝悬空输入。

验证（tests/test_workflow_v7.py 新增第 6 组）：alpha 工作流绕过后保存节点接回
VAEDecode（`["7", 0]`）、`10/486/11/485/12` 整链删除无悬空；原有 5 组回归全过。

## v7.0.0（重大架构变更：基础工作流体系 / 底模库 / 漫画表情包功能线移除）

主版本号 6 → 7：移除整条漫画/表情包功能线 + 出图工作流体系重构（基础工作流库 + 节点自动定位），
均为破坏性/架构级变更。旧数据不迁移、可继续使用（列表打「旧版」标记）。

### 一、移除（breaking）

- 漫画/表情包功能**全线移除**：`comic.py` 删除；`/表情包`、`/漫画`、`/meme`、`/comic` 等指令、
  `comfyui_comic` / `comfyui_meme_img` LLM 工具、表情包意图强路由、boogu 造词、
  会话记忆 comic 剔除、图库补标、`kind:comic` / `prompt_slots` / `boogu_*` /
  `special_features` / `enable_comic_llm` / `default_comic_workflow` 配置全部退出；
- WebUI「功能配置」页保留壳子但清空漫画/表情包相关项（该功能线后续整体重写）；
- 全仓 grep 校验无残留引用；`test_logic` 相应断言同步更新。

### 二、底模库（新增）

- 底模从自由文本升级为实体库（`basemodel_store.py`，data_dir/basemodel.db）：
  名称、模型文件名（与工作流按文件名自动关联，同名保存即去重覆盖）、
  **提示词风格**（自然语言可掺杂标签 / danbooru 标签，独立于 danbooru 适配开关）、
  **支持语言**（多选，暂中/英）+ **优先语种**、danbooru 适配、描述、封面；
- C站采集（`basemodels/fetch`）：civitai 链接抓标题/描述/封面，或图片直链直下；
- WebUI 新增「底模库」页（卡片列表 + 编辑 + 封面上传/直链）；
- 封面基建：`basemodel_assets/` 目录、`/basemodel/file` 独立直链、
  `v-cover-lazy` 指令支持 `bm:` 前缀、`useCover`/`CoverEditor` 支持 scope。

### 三、基础工作流库（新增，替代手动拷 JSON 文件）

- `workflow_parser.py`：解析即校验——必须是 ComfyUI API 格式、**单采样器**、**单主模**、
  正/负向/宽高/保存节点可唯一定位，任何一条不满足**拒绝入库**并给出全部原因；
- 解析产物（角色注记）：类型（文生图/图生图，按有无 LoadImage）、正/负向节点+**输入框名**
  （沿连线上溯定位文本源节点；Qwen 一体编码器自动区分 `prompt`/`negative_prompt`）、
  宽高节点、底模源、内置 LoRA 链（含模型名）、放大链（loader/apply/当前模型，溯源可穿过
  `easy cleanGpuUsed` 透传节点）、清理显存节点、保存节点（类型/格式/质量能力）、采样器默认值、
  子图冒号 ID 标记；
- `workflow_store.py`：SQLite（data_dir/workflow.db）+ **原始文件落盘关联**
  （`workflow_uploads/<名>_<sha16>.json`，永不修改，可追溯）+ 同名覆盖更新 +
  **删除保护**（被出图工作流引用时拒绝并列出引用清单）+ 重解析；
- WebUI 新增「基础工作流」页：拖拽/粘贴上传 → 解析报告 → 卡片管理
  （编辑/C站采集/封面/重解析/删除），独立 WebUI 同步支持全部路由。

### 四、创建的工作流配置重做

- 新增「基础工作流」引用（`base_id`）：选中后节点全部按解析注记自动定位，
  **节点 ID 手填全部隐身**（旧的手动配置收归旧版模式，列表打「旧版」标记）；
- 语义化覆盖开关（全部「留空/默认=跟随基础工作流」）：
  - 采样器：固定种子（留空随机）、步数、CFG、采样器/调度器（标题中文、选项英文、
    可搜索可手输，内置 ComfyUI 最新版全量清单）、噪点（图生图才可覆盖）；
  - 放大：绕过内置放大链 / 注入放大链（基础图无放大链时，填模型名）；
  - 清理显存：基础图没有时注入 `easy cleanGpuUsed`；
  - 保存：格式/质量——基础图保存节点不支持时**运行时替换为 SaveImageExtended**
    （原节点删除避免双份落盘；服务器缺节点包需自行安装）；
  - **LLM 注入说明**（llm_notes）：使用该工作流出图时通过 `comfyui_workflows`
    工具注入给 LLM 的用法说明，默认空不注入；
- LoRA：基础图内置 LoRA 在编辑弹窗明示（**不可删除、可禁用=强度置 0**）；
  运行时 `apply_loras` 新增 `protected_nodes` 保护机制——用户配置的 LoRA 只注入新节点，
  **绝不覆写内置 LoRA 的模型名**（mmh1.6 的 Turbo-ANIMA 这类内置必需 LoRA 从此安全）。

### 五、运行时

- 出图加载分支：`base_id` 工作流 → 从库取底图（`json.loads` 全新副本即克隆）→
  解析注记注水进 wf 副本 → 后续出图管线零改动复用 → 覆盖应用
  （采样器覆盖 / 放大三态 / 清理注入 / 保存替换）；
- 旧版（无 base_id）工作流走原文件路径，行为完全不变。

### 六、顺手修复的既有 bug

- **LoRA 锚点随机误选**（严重）：锚点收集把采样器的 `positive`/`latent_image`
  （同为 slot0）误收进 model 源候选，再用 `next(iter(set))` 随机取——字符串哈希随机化
  导致每次进程随机，LoRA 偶尔被注到正向编码节点上且不可复现。现按输入框名 `model`
  过滤 + loader 节点优先 + 排序确定化；
- `_inject_loras` 告警分支把 4 元组按 3 元组解包，触发即 TypeError；
- 测试 mock 的 `/history/<pid>` 返回 entry 本身（真实 ComfyUI 返回 `{pid: entry}` 映射），
  集成测试从此永久失败；danbooru mock 的 tags 返回 list 而客户端期望字符串。

### 七、验证

- 新增 `tests/test_workflow_v7.py`（5 组：标准解析/双采样器拒绝/子图+一体编码器/
  存储全套含文件关联与删除保护/运行时手术）全过；
- `tests/test_logic.py` 1–4 稳定全绿（修复锚点 bug 后确定性通过）；
- `main.py` / `workflow_builder.py` / 新模块 compileall 通过；前端 vite 构建通过。

## v6.3.5（新功能：工作流支持自定义正向/负向输入框名，接入 Qwen 系自然语言工作流）

现象：接入 `qwen_image_2.1` 工作流时，正向提示词怎么配都「注入成功」却不出效果，
图永远用 JSON 里写死的提示词——日志无任何报错，非常隐蔽。

根因：主正向/负向注入写死往节点的 **`text`** 输入框写字
（`set_text_node(prompt, positive_node, "text", ...)`）。SDXL 系工作流的
`CLIPTextEncode` 输入框确实叫 `text`，但新一代自然语言系工作流的输入框名不同：

- Qwen 的 `TextEncodeQwenImage21`：正向叫 `prompt`、负向叫 `negative_prompt`；
- `easy positive`（ComfyUI-Easy-Use）：叫 `positive`。

往这些节点写 `text` 只是塞了一个没人读的多余字段——`set_text_node` 照样返回
True，注入静默失效。用 `workflow_builder` 真实函数对 qwen2.1 工作流逐项实测：
宽高注入、种子随机化、LoRA 锚点探测（`UNETLoader` 自动识别）、
`SaveImageExtended` 取图兜底全部通过，**唯一断点就是输入框名**。

修复（`main.py` / `_conf_schema.json` / WebUI）：

- 工作流配置新增 **`positive_field`** / **`negative_field`** 两个可选键，
  留空默认 `text`，完全向后兼容（SDXL 系工作流一行都不用改）；
- 主正向注入、负向注入、LoRA 预设追加、LoRA 触发词追加四处注入点全部改读该配置；
- WebUI 工作流编辑弹窗「节点配置」区新增「正向输入框名 / 负向输入框名」两个输入框。

Qwen 2.1 工作流接入示例：`positive_node` 与 `negative_node` 都填编码节点 ID
（如 `471:452`，子图导出格式带冒号的 ID 也支持），`positive_field=prompt`、
`negative_field=negative_prompt`；宽高节点留空自动探测。注意 cfg=1 时负向词
本就不参与采样，负向配置主要为了占位与未来切换 cfg。

验证（uv + Python 3.12 跑真实函数）：配置 `positive_field=prompt` 后正向
提示词成功覆盖 `471:452.prompt`；未配置 field 时仍写 `text`（向后兼容用例）；
`main.py` compileall 通过、schema JSON 合法。

## v6.3.4（修复：提示词里的 stickers 被误判成表情包意图，强行改走表情包工作流）

现象（log1.log 实录，2026-09-23 12:12）：用户没提任何表情包诉求，LLM 调 `comfyui_draw`
也明确指定了 `workflow='动漫串'`，工作流决策日志确认「最终选用工作流=动漫串」，
但随后【路由】报「漫画工作流『表情包』强制造词（意图命中=True）」，
工作流被强行改写成「表情包」，出图带气泡带大字，完全不是用户要的自拍。

根因（`comic.is_comic_intent` 两个缺陷叠加）：

- **意图判定把 LLM 生成的画面提示词也拼进去扫**（`_t = f"{user_text} {prompt}".lower()`）。
  本次画面描述里有 `open storage box with snack bags and stickers beside her`
  （收纳盒旁的贴纸/贴纸袋——用户正在收拾房间），而关键词表里恰好有英文 `sticker`；
- **英文关键词走 `str.find()` 纯子串匹配，无词边界**：`stickers` 包含子串 `sticker`
  → 命中 → `_keyword_negated` 附近无否定词 → `意图命中=True` → 强路由改写工作流。
  用户从头到尾没说过「表情包/meme/sticker」。

修复（`comic.py`）：

- 英文关键词 `meme` / `sticker` 改用 `\b(?:memes?|stickers?)\b` **整词正则**匹配
  （`stickers`（贴纸）这类复数在提示词语境里是正常场景词；用户原话里整词出现仍能命中）；
- 英文关键词**只扫用户原话**，不再扫画面提示词——提示词是 LLM 撰写的场景描述，
  任何场景词都可能引爆误路由；用户原话里的英文命中仍保留 `_keyword_negated`
  否定词排除（「不要 meme」不触发）；
- 中文关键词（表情包/表情图/梗图）维持原行为：用户原话 + 提示词都扫、
  否定词排除不变（中文子串歧义小，且历史上没有误判案例）。

验证（uv + Python 3.12 跑真实函数，9 用例全过）：实测翻车案
（原话「你怎么变成猫娘了」+ 提示词含 `stickers`）→ 不再命中；「不要发表情包」仍排除；
「来个表情包」「发个 meme」「我想要 stickers」正常命中；提示词里的英文词不再参与判定；
`comic.py` / `main.py` compileall 通过。

## v6.3.3（修复：设置封面不实时刷新 / 大图不是原图画质）

现象（用户实测两条）：① 点「设为封面」后列表封面还是旧图，**必须刷新浏览器**才更新；
② 点开大图看着是缩略图画质，不是原图。

根因：

- **封面不更新**：`loadCovers()` 的待办筛子是 `!coverUrls[cid]` —— 只问「这张卡有没有缓存」，
  不问「缓存的是不是现在这张图」。换封面时 `cid` 不变、缓存里躺着旧 data URL，于是永远命中缓存；
  刷新浏览器才好的原因就是这个缓存随页面重建才清空。
- **大图发糊**：查看器确实请求了 `size=orig`，但内嵌页/独立页的大图都是 **base64 塞进 JSON**
  传回来的 —— 几 MB 原图编码 + 序列化 +（内嵌页）postMessage 转发，很容易超过 bridge 默认
  **6 秒超时**，而 `openRefViewer` 的 `catch {}` 把失败整个吞掉、静默留着 640px 缩略图占位，
  看起来就像「原图本来就是糊的」。

修复：

- 新增 `coverRefId[cid]` 记账，待办条件改成「没缓存 **或** 缓存对应的 ref id 变了」，
  换封面 / 删掉当前封面（回落成另一张）/ 自动关联改封面都能立刻反映；删卡时一并清账。
  记账放在取图**之前**，单张失败不会每张都重试。
- 独立通道新增**参考图二进制直链** `GET /char/ref?id=<refId>[&size=N]`
  （`standalone_webui._handle_char_ref`，带 token 鉴权，注册在通配静态路由**之前**）：
  给了 `size` 才缩放，否则原图字节直返 + `Cache-Control: max-age=31536000`。
  前端 `bridge.characterRefUrl(id, size, ver)` 生成带 token 的 URL，`ver` 传 sha 片段做缓存击穿。
  - 查看器：独立模式直接用该直链（原图、浏览器缓存、不经 base64）；内嵌页仍走 bridge，但
    **超时放宽到 30s**，失败再退一步要 `size=1600` 的大缩略图，并把原因 `message.warning` 说出来，
    不再静默假装是原图。
  - 列表封面：独立模式下也改用直链（取 640，比原来的 320 在高 DPI 下更清晰）；
    文件已不在（`exists === false`）时仍走 bridge 分支，避免显示破图标。

验证（桩服务器实现 `/api/character/*` + `/char/ref`，真走独立模式传输）：列表封面初始为
`/char/ref?id=101&size=640&v=sha101&token=…`，点「设为封面」后**未刷新浏览器**即变成
`id=102&v=sha102`；点缩略图 → 查看器 `currentSrc` 为 `/char/ref?id=101&v=sha101`（无 size = 原图直链）。
再把 `__ANIMA_STANDALONE__` 关掉模拟 AstrBot 内嵌页，确认走的是
`character/ref/image {id:"101", size:"orig"}`。控制台无报错。
`test_character.py` 99 项、`test_character_webui.py` 109 项仍全绿；
`vue-tsc` 对 `CharacterView.vue` / `ItemViewer.vue` 无新增错误（`bridge.ts` 第 74/121 行两处
类型报错是既有问题，本次只在 368 行加函数，未一并改）。

## v6.3.2（修复：角色卡列表封面没打码）

现象（用户实测）：v6.3.1 的 NSFW 打码只覆盖了抽屉里的三处（参考图分区、锚点缩略图、抽屉封面），
**列表页的封面原样显示** —— 卡片视图的 3:4 大封面和表格视图的 48px 小封面都还是清晰的，
等于最容易瞄到内容的那个位置反而没遮。

根因：列表封面走的是另一条渲染路径 —— 卡片视图直接 `:src="coverUrls[c.id]"`，表格视图在
`columns` 的 `render` 里用 `h("img", ...)` 手工拼，两处都没接打码逻辑；而「封面是哪张图」由
`coverRef()` 决定（显式 `cover_ref_id` 优先，未设则回落第一张），所以打码判断也必须走同一个来源，
不能拿 `refs[0]` 凑。

修复：

- 新增 `isCoverBlurred(c)` = `isBlurred(coverRef(c))`，与详情里那三处共用同一个阈值判断
  （阈值来自 `gallery._nsfw_threshold()`，`nsfw_score < 0` 未检测不打码）。
- **卡片视图**：封面图加 `nsfw-blur`，叠 🔞 遮罩与「点卡片查看」提示；遮罩 `pointer-events: none`，
  点卡片照常进抽屉（抽屉里封面也是打码的，右下角可临时解除）。
- **表格视图**：封面列改成带 `overflow: hidden` 的定位容器，图打码 + 右上角 🔞 角标，
  悬停提示「NSFW 已打码，点『查看/编辑』进详情看原图」；无封面仍显示「—」。

验证：桩桥 + 无头 Chrome 实测两种视图 —— 显式封面（0.91）与自动回落的第一张（0.77）都打码，
无图角色不误伤；控制台无报错。`vue-tsc` 对 `CharacterView.vue` / `ItemViewer.vue` 无新增错误。

## v6.3.1（角色卡修复：创建者丢了 QQ 号 / 锚点图删不掉 / NSFW 图不打码）

现象（用户实测反馈三条）：① 创建者只记到昵称，**QQ 号是空的**；② 锚点条目里的图片没有删除入口，
「现在图片无法删除」；③ 有的参考图是 NSFW，面板里直接原样显示，需要模糊效果。

根因：

- **QQ 号丢失**：`actor_label()` 依赖 AstrBot 的 `event.get_sender_id()`，而 4.28.1 的实现是
  `if sender and isinstance(sender.user_id, str): return sender.user_id` —— OneBot11 / NapCat 回上来的
  `user_id` 是 **int**，判定不成立直接返回空串，于是「昵称(QQ号)」退化成只剩昵称。
  （同一个坑还潜伏在插件其它用 `get_sender_id()` 的地方，本次只修角色卡这条链路，其余未动。）
- **删不掉**：v6.3.0 改版时把删除按钮留在了「参考图」分区，锚点分区只剩缩略图；而且参考图分区里
  `n-popconfirm` 套 `dialog.warning` 成了二次确认，点起来像「没反应」。
- **不打码**：角色卡只存了 `nsfw_score`，前端只把它做成一个小标签，从没参与渲染。

修复：

- `character.actor_label()`：核心接口返回空时**自己兜底**读 `message_obj.sender` 的
  `user_id / qq / uid`（int 也收）与 `card / cardname / nickname / nick`；再兜一层私聊 `umo` 尾段。
  群聊的 `umo` 尾段是**群号**，绝不能当用户 id 用（会把整群记成创建者），所以只在
  `is_private_chat()` 为真时取 —— 注意它是方法不是 property，直接读属性恒为真值。
- 面板侧「谁」：面板只有口令鉴权、没有登录用户，因此角色卡页工具栏新增**操作者身份**
  （昵称 + QQ 两个输入，存 localStorage，沙箱 iframe 下走 `lsGet/lsSet` 兜底），建卡 / 建锚点 /
  上传 / 图库导入都带上 `created_by`；后端 `_norm_actor()` 只做规范化（压换行与控制字符、限长 48、
  空则回落「WebUI 控制台」），不校验真伪 —— 能进面板的人本来就有写权限。**更新卡片不会改写创建者**。
  raw 二进制上传（独立通道形态）走 `x-created-by` 头。
- 锚点条目缩略图加**就地删除**（左上角 ✕ + 确认），不必再切到「参考图」分区找按钮；
  参考图分区的删除去掉二次确认，并把「引用图库原图的记录只删记录、图库里的图不会被删」
  写进确认文案。
- NSFW 打码：口径与图库同源 —— `character/list` 新增回传 `nsfw.{threshold, blur_default, enabled}`
  （取自 `gallery._nsfw_threshold() / _nsfw_default_blur() / _nsfw_enabled()`，三项**分别**兜底，
  避免旧图库缺某个方法时连阈值一起丢）。缩略图（参考图分区、锚点分区、抽屉封面）分数 ≥ 阈值时
  `blur(12px)` + 🔞 遮罩「点击查看」；点开放大后右下角可**临时解除/恢复**（`ItemViewer` 新增
  `nsfw` / `blur-global` 两个可选 props，其它调用方不受影响）；工具栏「NSFW 打码」开关存本地
  `anima_char_nsfw_blur`，用户没拧过开关时跟随插件配置的默认值。`nsfw_score < 0`（未检测）不打码。

测试：`tests/test_character.py` 92 → 99 项（新增 7 项钉住身份取值：int user_id、群名片优先、
私聊 umo 兜底、**群聊不得把群号当用户 id**、无事件返回空）；`tests/test_character_webui.py`
97 → 109 项（新增 12 项：`_norm_actor` 规范化与回落、建卡/建锚点/上传/图库导入都记到自报身份、
更新不改写创建者、raw 上传读 `x-created-by`、列表回传阈值 0.42 与打码默认开关）。
前端实测（桩桥 + 无头 Chrome）：设置身份后按钮显示「👤 冒烟昵称(123456789)」，上传的新参考图
创建者正是该身份；锚点缩略图 ✕ → 确认 → `character/ref/delete {id:101}` → 缩略图 3 → 2；
0.91 / 0.77 / 0.5 三张打码、0.02 与 -1 不打码；点打码图进大图初始为模糊，点「🔞 恢复模糊」解除。
`tests/test_logic.py` 的 LoRA 分离注入断言仍是 v6.3.0 之前既有失败（`workflow_builder` 未动）。

## v6.3.0（角色卡：出图自动关联锚点 + 创建者留痕 + 拖拽上传 + 详情排版改版）

需求（用户明确，三条）：① 「按道理如果用户配置了锚点，应该自动关联生成的图片」；② WebUI 上传
角色卡图片「有点呆」——点一下直接弹系统文件框，没有弹窗、不能拖拽；③ 角色卡详情排版丑，而且
**看不到是谁、什么时候、以什么方式创建的角色卡**，服装/形象提示词（锚点）同样查不到出处。

问题定位：

- 出图链路在 `_do_draw` 归档成品图后就把它交给图库和发送流程了，`land_ref` 只有三个人工入口
  （WebUI 上传 / `/角色 参考图 记住` / 工具 `add_ref`），**没有任何回写**，所以「配了锚点」和
  「图挂到锚点下」完全是两件事。
- 数据层根本没有「创建者」这个概念：`characters` 只有 `source`（且除工具外所有入口都写死默认值
  `"user"`，等于没记录）、`character_anchors` 连 `source` 都没有、`character_refs` 只有一句
  `note`（"WebUI 上传" / "指令录入"）；WebUI 侧只有口令鉴权、没有用户体系，所以「谁」只能记渠道名。

修复：

- **自动关联（`character.auto_link_generated`）**：注入阶段把命中的 `(角色卡, 锚点)` 记进
  `_card_hits`，图库归档拿到 `_final` 后按锚点挂图。三条刻意的取舍：
  - **引用不复制** —— 新增 `CharacterStore.store_ref_link()`，记录直接指向 `gallery/` 里的成品
    （内容寻址、按 sha 去重、`external=1`），一张 2~3MB 的图不再抄第二份；`delete_ref()` 对外部
    记录只删记录**不删文件**，反之图库里删原图，卡片侧靠既有的 `exists` 显示「文件已不在」+ 红框。
  - **上限只裁自动图** —— `trim_auto_refs()` 按锚点保留最近 `auto_link_keep`（默认 6）张
    `origin='auto'`，人工上传 / 指令录入 / 图库导入的永不自动删。
  - **封面只在空卡时设** —— 角色原本一张图都没有才自动设封面，人工挑过的封面永不被覆盖。
  - `auto_inject=false` 时锚点没参与出图 → 不记命中、不关联（否则是错误归因）；NSFW 复用出图链路
    已算的 `_nsfw_pre`，不再推理第二次。
- **创建者留痕**：三表补 `created_by`，`character_anchors` 补 `source`，`character_refs` 补
  `origin` + `external`（全走 `_ensure_columns` 迁移，老库平滑升级、老数据显示「未记录」而不是空白）。
  身份统一由 `character.actor_label(event)` 生成 `昵称(QQ号)`；WebUI 写 `WebUI 控制台`；
  LLM 工具没有 event，用 `plugin._last_event` 反推触发者写成 `AI 工具·昵称(号)`；
  `/角色` 各写入点 `source="command"`、工具 `source="llm"`、WebUI `source="webui"`、导入 `created_by="导入"`。
  重复建卡只在 `created_by` 为空时回填，不改写既有归属。
- **上传弹窗**：`n-upload` + `n-upload-dragger` 支持拖拽与多选，`:custom-request` 逐张走 bridge
  `apiPost`（页面跑在没有 `allow-same-origin` 的 sandbox iframe 里，组件不能自己 fetch），
  弹窗内含归属锚点选择、从图库按 sha 导入、成功/重复/失败计数；删掉原来的隐藏 `input type=file`。
- **详情排版**：抽屉 560 → 720，顶部封面缩略图 + 角色名/别名 + 人格/作品/LoRA chips +
  `n-descriptions` 元信息条（创建者 / 创建方式 / 创建时间 / 最近更新 / 主锚点 / 锚点与图片数），
  下面 `n-tabs` 分「锚点 / 参考图 / 身份与设置」；锚点条目把操作按钮提到标题行、补类型标签与
  「谁在何时以何种方式创建」；参考图按锚点分组，每张显示来源标签、上传人、时间，缺文件红框提示。
  列表卡片与表格视图同步补创建者 / 创建方式 / 创建时间。
- **配置**：`character_card` 新增 `auto_link_ref`（默认 true）、`auto_link_keep`（默认 6，0=不限）、
  `auto_link_cover`（默认 true），`character/list` 回 `auto_link` 供前端说明「每锚点保留最近 N 张」。

踩坑：`auto_link_generated` 最初把 `store_ref_link` 整个丢进 `asyncio.to_thread`，测试表现为
「出图正常但一张也没关联上」，只有一行 warning —— sqlite 连接是本线程创建的，跨线程用直接抛
`SQLite objects created in a thread can only be used in that same thread`。现只把**文件哈希**放线程池
（`CharacterStore.file_sha256`），库操作留在事件循环内同步执行。

测试与验证：`tests/test_character.py` 79 → 92 项（新增 13 项覆盖创建者留痕、引用式落地、外部文件
不被删、上限只裁 auto、封面只在空卡时设、开关关闭不关联），`test_character_webui.py` 97 项全绿；
前端用桩桥（伪造 `window.AstrBotPluginPage`）在本地无头 Chrome 实测：列表 / 详情三个分区 / 上传弹窗
均正常渲染、控制台无报错，选择文件上传后 `character/ref/upload` 正确带上 `character_id` +
`anchor_id` 且列表由 5 张刷新为 6 张。拖拽事件因 `DataTransfer.webkitGetAsEntry()` 在合成事件下
返回 `null` 无法脚本模拟，走的是 naive-ui 参考 `n-upload-dragger` 用法。

已知边界：`_do_draw_nai_style`（NAI / OpenAI 兼容平台）在平台分流处提前 `return`，本来就不走角色卡
注入，因此也不会自动关联 —— 属既有取舍的延伸，不是本版回归。

## v6.2.2（NAI 平台：不再默认补画师串 — 「没传就用默认」只适用于负面提示词）

需求（用户明确）：调用方**已经给了提示词**时，不要再自动补平台默认画师串。理由：画师串往往
**就在提示词里**（从 NAI 网页端/站点整段贴出来的串写法千变万化，靠正则只能兜住 `artist:` 这种常见形式），
或者调用方会**显式传** `artist` 参数——此时再叠一份平台默认串就是两份画师串打架、画风跑偏。
负面提示词**相反**：用户没传就照旧套默认（这条不变）。

修复：

- NAI 平台条目新增开关 **`auto_artist`（自动补画师串），默认关闭**；`_do_draw_nai_style` 的画师串
  优先级改为：① 调用方显式指定（点名/预设名）→ ② 指令路径的「明确不用」哨兵 → ③
  **未开启 auto_artist → 不补任何画师串** → ④ 开启后且提示词已自带 `artist:` 串 → 仍不叠加 →
  ⑤ 开启后按平台「默认画师串」→ ⑥ 开启后兜底第一个启用预设。
  即：默认行为 = 「没传就不用」，只有管理员显式打开开关才恢复旧的「自动套默认」。
- 前端「平台编辑 → NAI」新增「自动补画师串」开关（新建平台默认关），并把「默认画师串」的说明
  改成「仅在自动补画师串开启、且出图未点名画师串时生效」，不再让人误以为一定会用（旧文案
  「出图未点名画师串时自动使用该预设内容」在本次改动后已不成立）。
- `comfyui_draw` 的说明同步：`artist` 不传时**不会**补任何默认画师串（提示词自带或显式传的都算已指定）；
  反面情况写明「用户没给负向时插件会照常套默认负面词，不用管」，避免模型误补画师串或误传负向。
- 指令路径（`/nai画` 等）行为不变：始终传显式值（画师串名或「不用」哨兵）。
- 平台连通性测试（WebUI「测试」按钮）仍按第一个启用预设出图 —— 那是管理员主动验证平台配置，
  且测试提示词里不含画师串，保留可用来确认预设是否生效。

测试：`tests/test_nai_params.py` 增至 4 组（新增第 4 组 7 项**源码级**检查：main.py 读取 `auto_artist`、
「未开启则不补」分支存在且排在平台默认串分支之前、开启后的预设兜底仍在、前端开关与默认 false、
工具说明文案含「不会补任何默认画师串」）——这条约定横跨后端分支 + 前端开关 + 工具说明，
只改一半就会出现「说明说不补、实际还在补」，故用源码级断言钉住。

## v6.2.1（NAI 平台：采样器/噪声/cfg 归一 — 用户写的「DPM++2Msde」此前被静默换掉）

需求（用户提出）：核对 `comfyui_draw` 走 NAI 平台时能不能传**正向 / 负面提示词**与**调度器参数**
（采样器 / 步数 / scale / cfg / 噪声调度），并且**用户已经给了提示词就原样画，不要画蛇添足加内容**。

结论：正向 / 负面 / 参数本来就支持（`prompt` → `tag`、`negative_prompt` → `negative`、
`steps` / `sampler` / `cfg` / `noise_schedule` / `artist` 逐项透传），但有三个**「假生效」**问题：

1. **采样器名认不出却被静默换掉**：LLM 工具（和用户）说的是人类写法（`dpm++2msde`、
   `DPM++ 2M SDE Karras`），而 NAI 上游只认内部枚举名（`k_dpmpp_2m_sde`）。
   旧代码拿内部白名单硬比，命中不了就回落 `k_euler_ancestral` ——
   用户点名了采样器、实际跑的是另一个，日志里也不出声（上游 `normalizeV4Sampler`/Nai2API
   同样是 unknown → 静默替换），肉眼几乎无法发现。
2. **噪声调度没归一**：`Karras` / `karras schedule` 这类写法原样透传；
   而「DPM++ 2M SDE **Karras**」这种把调度写在采样器名里的常见写法完全没被识别。
3. **cfg 语义只有一个入口**：NAI 网页端「CFG」其实是两个框——引导强度（Guidance，参考字段
   `scale`，常用 4~8）与 CFG Rescale（缩放引导值，参考字段 `cfg`，**0~1**，v4/v5 默认 0）；
   中转站（Nai2API）同样 `scale` 1~20、`cfg` 0~1。旧代码把 LLM 的 `cfg` 一律当引导强度，
   于是用户按网页端习惯给 `0.3` 这类重缩放值时会被 clamp 成 `1.0` ——
   引导强度被压到最低（画面糊、不听话）、重缩放又根本没生效，属双重错误。

修复（`nai_client.py` 新增「NAI 生图参数归一」一节，`main.py` 配套）：

- **采样器归一** `normalize_nai_sampler()`：压扁写法（去空格/加号/下划线、忽略大小写）后查别名表，
  覆盖 A1111 系 UI 名（`DPM++ 2M SDE`、`DPM++ 2S a`、`DPM++ 3M SDE`、`DPM2`、`Euler a`、`DPM fast`…）、
  站点简写（`dpm++2msde`）与 NAI 内部名本身（幂等）；名字里带的 `Karras` 等调度词会被拆出来。
  识别不出则原样透传（保留旧模型可能有 v3 专属采样器的余地）+ **打日志告警**，
  彻底消灭「静默降级」。
- **噪声调度归一** `normalize_nai_noise()`：`karras / native / exponential / polyexponential`
  四种参考取值，忽略大小写与装饰词（`karras schedule` 也认）。
  优先级：用户显式传值 → 采样器名里带的调度词 → 平台默认 → `karras`。
- **cfg 自适应拆分** `resolve_nai_cfg()`：一个入参按数值落到正确字段 ——
  `0~1` → CFG Rescale（引导强度回落平台默认）、`>1` → 引导强度（重缩放回落平台默认），
  各自按参考范围 clamp（scale 1~20 / rescale 0~1）。该方法被 `_gen_nai` 与
  `_do_draw_nai_style` 的**归档**共用，因此大图详情里显示的也是**真实生效值**（此前显示的是用户原话）。
- **参数日志**：`_gen_nai` 每次出图前打印一行生效参数（steps / scale / cfg / sampler / noise / 型号 / 是否中转），
  采样器被归一或被兜底时另有 INFO/WARNING，用户与排障都能一眼核对。
- **不画蛇添足**：提示词里已自带画师串（用户从网页端整段贴出的串，形如 `artist:xxx,,`）时，
  **不再叠加平台默认画师串**（两份画师串会互相打架）；`comfyui_draw` 的说明补上一条铁律 ——
  用户贴出提示词/参数块时逐字原样绘制，不改写、不翻译、不补质量前缀与任何额外内容，
  参数块的中英文标题（Sampler/采样器、Steps/步数、Noise/噪声）按语义对应填入。

测试：新增 `tests/test_nai_params.py`（50 项断言：18 个采样器写法 + 9 项白名单自映射 + 10 个噪声写法 +
13 个 cfg 拆分/越界/容错/兜底）。cfg 用例刻意让平台默认取「引导 6 / 重缩放 0.1」两个不同的值，
任一分支走错（拿默认值顶替或字段串位）都会被立刻抓到。运行：
`uv run --no-project --with aiohttp python tests/test_nai_params.py`。

## v6.2.0（工作流页：星标 + 星标筛选 + 排序）

需求：工作流太多太乱，要**星标**（可只看星标）与**排序**（按创建时间 / 更新时间，正序 / 倒序；
默认创建时间倒序）。

- **星标**：工作流条目新增 `starred` 字段（已在 `_conf_schema.json` 声明，AstrBot 原生配置页也能看到开关）；
  卡片标题前有 ☆/★ 按钮，点击即存（写回 `config.workflows`，失败自动回滚），星标卡片描边高亮；
  工具栏显示「星标 N / 总数」。
- **星标筛选**：工具栏「★ 仅看星标」开关，与既有的类型筛选（文生图 / 表情包·漫画）、关键词搜索**叠加生效**。
- **排序**：工具栏两个下拉——字段（按创建时间 / 按更新时间 / 按名称）+ 方向（倒序（新→旧）/ 正序（旧→新）），
  外加「重置排序」。选择与星标筛选状态**记忆到本地**（`lsGet/lsSet`，带内存兜底），下次打开保持。
  - **「创建时间」不新增字段**：数组顺序本身就是创建顺序（新建是 `unshift` 到最前 → 索引越小越新），
    因此老配置**无需迁移**即可按创建时间排序；默认「创建时间 + 倒序」= 原顺序，升级后列表观感不变。
  - **「更新时间」**用新字段 `updated_at`（毫秒时间戳，编辑保存时打点）；从未编辑过的条目视为 0（排最后）。
  - 排序**稳定**：同值一律回落到「创建顺序（新的在前）」，不会出现刷新一次换一个位置。
  - 文案里注明了排序实现口径（创建时间＝列表顺序、更新时间＝最后一次编辑），避免误解。
- 既有交互未受影响：封面拖拽设置、点击看原图（v6.1.3）、按索引的编辑/复制/删除都仍按**原始数组索引**操作
  （列表项自带原索引，排序只影响展示顺序）。

测试：`tests/test_character_webui.py` 增至 **97 项**——新增 10 项源码级回归：星标开关与筛选存在、
排序三项与方向两项可选、默认值即「创建时间倒序」、选择写本地存储、保存编辑打时间戳、
星标失败回滚，以及 schema 确实声明了 `starred` / `updated_at`。

## v6.1.3（修复：工作流 / LoRA / 角色卡的「大图」发糊——查看器拿的是 640px 缩略图）

现象（用户反馈）：工作流、LoRA、角色卡点开**大图**都很模糊。

根因：`lora/image` 与 `character/ref/image` 两个接口**默认都返回 640px 压缩缩略图**
（当初为避免卡片列表一次内联几十张原图把页面卡死而做的取舍），而大图查看器
`ItemViewer`（工作流/LoRA 封面共用）调用的正是 `lora/image` → 放大后必然发糊；
角色卡的封面/缩略图同理。

修复：

- 后端两个图片接口都支持 **`size=orig`**：返回**原图字节**的 data URL（不缩放）。
  为防内存尖峰：单文件 >24MB 时拒绝并回 413（调用方回退缩略图）。缺省行为不变（缩略图）。
- `ItemViewer`（工作流 / LoRA 大图查看器）改拉 `size=orig`；
- 角色卡的参考图缩略图（详情网格 + 锚点条目下的小图）**支持点击查看原图**：
  先用缩略图占位、原图到达后替换（复用 `ItemViewer`，带标题「角色名 · #id（封面）」）。

> 卡片列表继续用缩略图（320/640px）——那是性能与清晰度的正确折中；只有「查看大图」走原图。

测试：`tests/test_character_webui.py` 增至 **87 项**——新增「角色参考图 size=orig 返回原图字节」
「缺省仍是缩略图」「LoRA/工作流封面 size=orig 返回原图」「缺省仍是缩略图」。

## v6.1.2（修复：下拉框绑空串导致「看着是空的、却要手动点清空」）

现象（用户反馈）：打开「新建角色」弹窗，绑定人格 / 关联 LoRA 两个下拉**看着是空的，却带着清空按钮**，
必须先手点清空才能正常选——原因是它们的值不是空，而是**空字符串**。

根因：`n-select` 只把 `null`/`undefined` 视为「无值」；绑成 `""` 时它会认为「有值」（于是显示清空按钮），
但选项里又没有 `value: ""` 的条目，所以既显示不出文字、又留着一个幽灵清空按钮。
首次实现时三个表单（详情 `form`、新建 `createForm`、锚点 `anchorForm`）的这两个字段都初始化成了 `""`。

修复：

- 三个表单的 `persona_name` / `lora_name` 统一改为 `string | null`，初始值与「清空」动作都写 `null`；
  从后端填充时 `(x || "").trim() || null`（`fillForm` / `openAnchorEdit`）。
- 提交前用 `nv(v) = String(v ?? "").trim()` 转回字符串（新建 / 保存卡片 / 保存锚点三处），
  后端接口契约不变。
- 顺带全站扫了一遍同类写法：`FeaturesView` 的「绑定工作流」同样是空串 → 一并改 `null`
  （加载时 `(r.workflow || "").trim() || null`，保存已有 `|| ""` 兜底）。
  其余 `n-select` 要么已用 `null`，要么有显式的空值选项并带文字标签
  （如筛选的「全部」、底模的「（通用）」、分类的「（未分类）」），属有意设计，未改动。

测试：`tests/test_character_webui.py` 增至 **83 项**——新增一组**源码级回归守卫**：
表单下拉字段必须声明为 null、新建/填充/提交三处语义正确，并断言不得再出现
`createForm.persona_name = ""`、`anchorForm.lora_name = ""` 这类写法；
另断言 `FeaturesView` 的工作流下拉同样使用 null。

## v6.1.1（角色卡片表单：关联 LoRA / 绑定人格 改为可搜索下拉；顺带修 webui_api 缺失 logger）

需求：关联 LoRA 做成**可搜索下拉**（里面只放**角色分类**的 LoRA）；绑定人格同样做下拉，
候选来自 **AstrBot 的人格列表**。

- **新接口** `character/options`（GET，双通道）：一次返回两样东西——
  - `loras`：LoRA 库里**分类=角色**的条目（精简字段：name / base_model / trigger_words[:200] /
    cover / enabled），另附 `lora_total`、`lora_role_total` 供前端提示「库内共 N 个，角色类 M 个」。
    为什么不复用 `/config`：LoRA 条目带 C 站描述（HTML，动辄数 KB），整份配置拉到角色页太重。
  - `personas`：AstrBot 的 `context.persona_manager.personas_v3`（去重、带 prompt 预览）+
    `default_persona`（`selected_default_persona_v3`）。取不到时回空列表、接口不报错。
- **前端**（`CharacterView.vue`）：详情表单、新建弹窗的「绑定人格」「关联 LoRA」，以及锚点弹窗的
  「覆盖 LoRA」全部改为 `n-select`（`filterable` 可搜索 + `tag` 允许直接输入未列出的名字 + `clearable`）；
  人格下拉会给默认人格标「（默认人格）」；LoRA 选项显示底模；**历史自定义值会自动补进选项**，
  避免已有卡片打开后下拉显示为空；角色类 LoRA 为空时给出一句指引（去 LoRA 页改分类或直接输入）。
- **顺带修复**：`webui_api.py` 多处使用了 `logger`，但该文件**从未定义**它
  （如平台测试入库失败的 except 分支）——一旦走到就会 NameError 把原始错误盖掉。
  现补模块级 logger（`from astrbot.api import logger`，非 AstrBot 环境回退标准 logging）。

测试：`tests/test_character_webui.py` 增至 **77 项**——新增「只返回角色分类 LoRA」「返回库内/角色类总数」
「人格列表来自 AstrBot 且去重」「返回默认人格」「persona_manager 不可用时不报错且 LoRA 候选仍可用」，
路由自检与独立通道分派自检各补 `options`。

## v6.1.0（角色卡片：锚点级多图 + 角色封面 + 列表卡片视图）

三项用户需求：① 给**锚点**传图片（可多张）；② 角色**封面**；③ 角色列表做成 LoRA 那种**卡片展示**（默认），
表格视图保留可选。

**数据模型**（`character_store.py`）

- `character_refs.anchor_id`（新）：图片可挂到某个**锚点**下，`0` = 角色级（不绑定锚点）。
  同一张图重复上传时**只挪归属**，不新建记录（内容寻址去重语义保持）。
- `characters.cover_ref_id`（新）：角色**封面**指向 `character_refs.id`；`0` = 未设 → 自动用第一张图。
- **补齐缺列迁移**：新增 `_ensure_columns(table, cols)`（`PRAGMA table_info` 判断后 ALTER，幂等、
  非「列已存在」的失败会记日志）——审计曾指出本库**完全没有升级路径**，加字段会静默失效；现已补上。
- 新方法：`set_ref_anchor()`（挪归属，锚点不属于该角色时自动降级为角色级）、
  `set_cover_ref()` / `get_cover_ref()` / `clear_cover_ref()`；`list_refs(char_id, anchor_id=None)`
  支持按锚点过滤，并标注 `is_cover`（显式封面）/ `is_cover_auto`（自动封面）/ `exists`。
- 边界处理：**删图**时若正是封面 → 清空 `cover_ref_id`（避免悬挂引用）；
  **删锚点**时其图片**不删**、降级为角色级（用户素材不该因为删锚点就丢）；
  导出/导入新增还原：图片归属按锚点名映射、封面按 sha256 匹配（导出 id 在导入后已变）。

**入口**

- `/角色 参考图 记住 <角色> [锚点名]`（带锚点名则挂到该锚点下）；
  `/角色 参考图 封面 <角色> [图片id]`（不写 id 则看当前封面）、`/角色 参考图 取消封面 <角色>`；
  `列表` 输出带 `@锚点名` 归属与 `★封面` 标记。
- `comfyui_character` 工具：`add_ref` 新增 `anchor_name`（挂到锚点下）；新增 action **`set_cover`**
  （`ref_id=0` = 清除封面）；`list_refs` 输出锚点归属与封面标记。

**WebUI 双通道**

- 新增 2 个 handler + 路由：`character/cover/set`（设/清封面）、`character/ref/anchor`（调整图片归属）；
  `character/ref/upload` 支持 `anchor_id`（JSON 字段或 `x-anchor-id` 头）；
  `character/ref/from_gallery` 支持 `anchor_id`；独立通道同步分派。

**前端**（`CharacterView.vue`）

- **视图切换：卡片（默认）/ 表格**，选择记忆在 `localStorage`（`anima_char_view`）。
- 卡片视图：3:4 封面图（懒加载、限 4 并发）+ 人格/停用角标 + 别名 + 作品/锚点数/图片数 +
  锚点名列表 + 关联 LoRA + 「详情/图片」「锚点」「删除」操作；停用卡片半透明。
- 表格视图：新增「封面」列（48px 缩略图）。
- 详情抽屉：**锚点条目下直接展示该锚点的图片**（56px 缩略图，★ 标封面）并带「＋ 传图」按钮
  （自动把上传目标切到该锚点）；参考图区新增「上传到」下拉（角色级 / 各锚点）、
  每张图显示归属 tag、「★封面 / 自动封面」标记与「设为封面」按钮；封面图带高亮边框。

**测试**

- `tests/test_character.py` 增至 **79 项**：新增锚点图过滤（按锚点/角色级/全部）、同图挪归属不新建、
  非法锚点自动降级、封面自动/显式/清除/删图后回落、删锚点图片降级保留、两个新列的迁移存在性、
  导出导入保留锚点归属与封面。
- `tests/test_character_webui.py` 增至 **69 项**：新增上传指定锚点（JSON 与 `x-anchor-id` 两种形态）、
  详情归属与自动封面标记、设/清封面、改归属、跨角色设封面报错、两条新路由与独立通道分派自检。

**文档**：README 的「角色卡片」小节补锚点图/封面/两种视图与相关指令行，数据目录与注入说明同步。

## v6.0.2（紧急修复：独立 WebUI 的 `/api/config` 全 405——方法表被同名条目覆盖）

现象（用户实测）：独立 WebUI 下 `/api/config` 全部 405（配置页读不出配置）。

根因：v6.0.0 为了修「独立通道可用 GET 触发破坏性操作」，在内嵌通道注册时登记
`webui_api.ROUTE_METHODS`（路径→允许方法），但填表用的是 `ROUTE_METHODS[key] = methods`——
而 `routes` 里存在**同一路径多条条目**的情况（一条声明 GET、另一条声明 POST）：

| 路径 | 条目 1 | 条目 2 | 覆盖后表里的方法 |
| --- | --- | --- | --- |
| `/config` | `get_config` GET（读配置） | `save_config` POST（存配置） | 只剩 **POST** → `GET /api/config` 405 |
| `/story/session` | `story_session_detail` GET | `story_session_update` POST | 只剩 **POST** → `GET /story/session` 405 |

即后一条把前一条覆盖了，导致声明为 GET 的方向被一律判为「方法不允许」。
（全仓核对：仅这两条路径属于同名多方法，其余端点不受影响。）

修复：

- `webui_api.py`：抽出 `build_route_methods(routes)`，按路径**归并**方法并去重
  （同时跳过 handler 为 None 的条目），`register_web_api` 改用它填表；
- `standalone_webui.py:_route_methods()`：匹配改为**精确前缀优先**
  （`表键 == /<PLUGIN_NAME> + 路径`），仅在前缀不一致（改过插件 id / 热更残留）时才回退后缀匹配，
  且取「段数最接近」的一条——顺带消除 `endswith` 的歧义（`/quota/config` 也 endswith `/config`）；
- `tests/test_character_webui.py`：新增 5 项回归——同名条目归并（`/config`、`/story/session`
  均须为 `{GET, POST}`）、handler 为 None 的条目跳过、精确匹配 `/config`=GET 与 `/quota/config`=POST。

影响范围提示：v6.0.0 与 v6.0.1 两个版本的**独立 WebUI** 均受此影响（内嵌页不受影响，因为它不使用方法表）；
升级到本版即恢复。

## v6.0.1（文档补全：README 与聊天内帮助都没有角色卡片）

问题：角色卡片做了 M1/M2/M3 四轮（v5.16.0~v5.18.0），但**文档一处都没写**——
`README.md` 全文搜不到 `角色卡片` / `/角色` / `comfyui_character` / `锚点` 的任何内容，
聊天内帮助（`/绘图帮助` 简单版、`/drawhelp` 完整版）也没有 `/角色` 一行。
功能可用但用户无从发现，属交付完整性缺口。

修复（纯文档，无行为改动）：

- `README.md`：
  - 数据目录清单补 `characters/<角色名>_<id>/`（参考图）、`character.db`、`story.db`；
  - 配置章节新增 `### character_card（角色卡片）`：`enabled` / `auto_inject` / `auto_group_multi` /
    `auto_bind_persona` / `default_weight` / `allow_user_edit` / `allow_web_fetch` 七个键的说明；
  - 主指令表新增 `/角色`（别名 `/角色卡`、`/character`、`/charcard`）；
  - AI 对话小节补「用对话设定角色卡」的示例；
  - 新增完整小节 `### 角色卡片（让「某个角色长什么样」变确定）`：概念模型（角色卡 / N 套锚点 /
    主锚点 / 参考图）、**锚点选择规则表**（提锚点名→用该套；没提→主锚点；「画你」→按人格绑定的卡）、
    注入与分组行为、**`/角色` 全部 13 个子命令表**、`comfyui_character` 的 14 个 action 清单、
    参考图两类用途与 12MB 上限、WebUI 管理入口与「参考图不随 JSON 导出」的迁移提示；
  - WebUI 控制台章节：模块清单从「八个」更正为「十个」（补上一直漏写的**剧情档案**与**角色卡片**），
    并各补一条模块说明。
- `main.py`：`/绘图帮助`（简单版）与 `/drawhelp`（完整版）各补一行 `/角色`，含子命令速览。

## v6.0.0（代码审计 + 一批确定性修复；角色卡片三期完成后的整备版本）

主版本号进位原因：本轮不是单一功能迭代，而是**全量代码审计 + 修复闭环**——覆盖绘图主链路、
角色卡片、WebUI 双通道、7 个 SQLite 存储层、打包/热更/版本链路与测试覆盖，并修正了多处
「文档承诺了但代码没做」与「两套通道语义不一致」的结构性问题。

### 审计范围与方法

三个只读子审计并行：① 绘图主链路 + 角色卡片（`main.py` 关键函数、`character.py`、
`character_store.py`）；② WebUI 双通道 + 前端（`webui_api.py`、`standalone_webui.py`、
`webui-src/`）；③ 存储层 + 打包/热更/版本 + 测试覆盖 + 文档漂移。全部结论都要求给出
`file:line` 证据。**正向结论**（未发现问题的部分）也一并记录，避免下次重复排查：
打包清单 `$includeList` 与仓库根 18 个 `.py` 一一对应无遗漏、`importlib.reload` 列表无差集、
版本号链路（metadata → 打包名 → 前端注入）一致、SQL 拼接口径安全（值全走占位符、
列名走白名单）、LoRA/工作流封面与 `/img/{sha}` 无路径穿越、分享落地页转义正确、
前端 `URL.createObjectURL`/事件监听均有释放。

### 已修复（按严重度）

**高**

1. **角色卡分组被自己的清理器拆掉**（`main.py` 注入时序）：`_sanitize_prompt_syntax` 的
   「元描述降权」会把注入生成的 `(…:1.20)` 分组降权成裸标签——锚点里只要含
   `hair between eyes` 这类带 and/with 的标签即触发，多角色分组结构被破坏、直接串味。
   → 注入整体**后移**到「sanitize + LLM 改写/翻译」之后：先清理不可信的模型产物，
   再叠加用户确认过的确定性锚点。同一改动还修掉了「`_llm_refine_prompt` 返回值整体覆盖
   positive，模型改写可能把分组拉平」的隐患。
2. **`/角色 参考图 删` 绕过 `allow_user_edit`**（`main.py`）：删除分支缺权限校验
   （只有「记住」校验了），非管理员可执行不可撤销的删除 → 补校验。
3. **独立 WebUI 可用 GET 触发破坏性操作**（`standalone_webui.py`）：catch-all 路由对
   GET/POST 一视同仁，`GET /api/quota/reset`、`GET /api/token/reset` 可被 GET（甚至
   `<img src>` 式 CSRF）触发，未设 token 时尤为危险 → 内嵌通道注册时登记
   `webui_api.ROUTE_METHODS`（路径→允许方法），独立通道 `_handle_api` 统一校验，
   不匹配返回 405；未注册路径保持原行为。
4. **图库「按编号取图」取错图**（`image_store.py`）：`_gidx_rank` 算编号时把
   `is_global=1` 的全局图算进去，而 `count_search`/`search`/`get_by_global_no` 没算
   → 同一编号在列表与取图之间指向不同图片 → 三处统一为
   `(is_public=1 OR is_global=1 OR user_id=?)`。
5. **剧情档案 `max_keep` 是空头支票**（`story_store.py`/`main.py`）：README 与配置项都承诺
   「超过按最早删除」，代码从未读取该键 → `story.db` 无限增长。新增
   `StoryStore.prune_sessions()`，在新开剧情时按 `max_keep` 裁剪（连带回合/图片记录），
   `-1` 表示不限。

**中**

6. **参考图上传在独立 WebUI 必然 413**（`standalone_webui.py`）：aiohttp 默认
   `client_max_size=1MiB`，而 handler 允许 12MB → 上传在进 handler 前就被拒（M3 功能在独立
   模式下实际不可用）→ `web.Application(client_max_size=24MiB)`。
7. **参考图大小无上限 + 同步读盘阻塞事件循环**（`character_store.py`/`main.py`）：
   指令路径此前无大小校验、直接 `read_bytes()` → store 层统一 12MB 上限并抛明确错误，
   指令侧读盘改走 `asyncio.to_thread`。
8. **锚点负向提示词被覆盖**（`character.py`/`main.py`）：`inject()` 只返回锚点负向，
   调用方直接覆盖 → 用户/模型原有负向被丢弃 → `inject(..., negative=...)` 改为**合并**。
9. **`add_anchor` 同名判定误命中**（`character_store.py`/`main.py`）：v5.18.1 用
   `get_anchor()` 判同名，而它末段有子串回退（「泳」会命中「泳装」）→「想新增」变成
   「偷改别人的锚点」→ 新增 `find_anchor_exact()` 精确比较。
10. **导出/导入丢主锚点、参考图不导入**（`character_store.py`）：`export_all` 不导出
    `primary_anchor_name`，而 `import_all` 恰用它恢复主锚点（等于死代码）；
    参考图也不在导入范围内 → 补导出主锚点名（并对旧导出用「下标映射」兜底）、
    按导出路径复制参考图文件（跨机/文件缺失则计数并提示）。
11. **`/gallery/retag` 在独立 WebUI 404**（`standalone_webui.py`）：内嵌通道有此端点、
    独立通道没分派 → 前端「补标表情包/漫画」在独立模式报错 → 补分派（走 `to_thread`）。
12. **会话工作流记忆存别名**（`main.py`）：`--wf <别名>` 记的是别名原文，读取校验只比对
    `name` → 记忆下一轮即被判失效清除 → 记录前先做别名归一。
13. **`/角色 改` 值含空格被截断**（`main.py`）：逐 token `split("=")` →
    `/角色 改 卡 作品=Neverness to Everness` 只写入「Neverness」→ 改为按「字段=」贪婪切分。
14. **迁移补列静默失败**（`image_store.py`）：`ALTER TABLE ... except: pass` 会把库锁/损坏
    一并吞掉，之后才炸「no such column」且毫无线索 → 非「列已存在」时记 warning。
15. **store 初始化假定 data_dir 存在**（`character_store.py`/`story_store.py`）：
    目录缺失时 `sqlite3.connect` 直接 OperationalError → 初始化时显式建目录。
16. **分享头像路径穿越**（`standalone_webui.py`）：`uid` 直接拼目录、无过滤
    （`/share/avatar/..` 可上跳）→ 限定 `[0-9A-Za-z_-]{1,64}` + `resolve()` 复检。
17. **分享令牌被写进日志**（`standalone_webui.py`）：拒绝分支把完整 query（含
    `share_t=令牌`）与令牌前 8 位打进日志 → 只记长度与来源。
18. **`standalone_webui` 用到未导入的 `os`**（`lora_assets_dir` 兜底分支会 NameError）→ 改用 `Path.cwd()`。

**低 / 清理**

19. 锚点 `sort_order` 用 `len()` → 删锚点后重号、排序不稳 → 改 `MAX+1`。
20. 删除仓库根误建文件 `$null`（PowerShell 重定向产物，23 字节），避免污染工作区。
21. 删除自述「用完即删」的遗留脚本 `tests/_tmp_quota_test.py`。
22. 文档/配置漂移对齐：配置页「剧情模式（仅私聊，被动记录）」与实现（主动推演）矛盾 → 改描述；
    `max_keep` hint 补清理时机；`docs/TODO-角色卡片.md` 的测试项数（35→62）、
    action 数（10→14）订正。

### 已知问题（本轮**未**修，需产品决策，已在审计报告中说明）

- **SSRF 面**：`/lora/fetch` 的 `direct_image` 分支可抓任意 http(s) 地址（含内网/metadata）；
  生图平台 `base_url` 也是用户可控且被后端直接请求。后者对「自建 ComfyUI/中转站在内网」
  是**刚需**，一刀切拦内网会破坏正常用法，故需先定策略（白名单 / 仅允许已保存平台 /
  可配置的私网允许开关）。
- **全局 `webui_api.request` 临时替换的跨请求竞态**：独立通道靠模块级变量替换 + 串行锁
  复用内嵌 handler，内嵌通道并发请求可能读到独立通道的 request 适配器。彻底修需把
  request 作为参数（或 contextvar）贯穿 handler，属较大重构。
- **存储层单连接契约**：各 store 用单连接且未设 `check_same_thread=False`，目前依赖
  「所有调用都在事件循环线程」这一隐式约定；一旦引入线程池访问 store 会直接报错。
- **`allow_user_edit` 在 WebUI 侧未生效**：WebUI（内嵌面板/独立服务）本身是管理员面，
  故未加限权；如需多人共用需另设机制。
- **会话级全局字典无 TTL**（`g_last_generated` 等 5 个）：按 session_id 的键从不清理，
  长期运行内存随会话数增长（每会话内部有长度上限）。
- **oplog/token 无保留期**、`tests/test_logic.py` 需 `astrbot` 已安装（仓库无 CI）。

### 测试

- `tests/test_character.py`：**62 项**（新增 10 项审计回归：精确名查找、不子串误命中、
  导出主锚点名、导入恢复主锚点、导入参考图、`inject` 合并负向、`story max_keep` 裁剪 ×4）。
- `tests/test_character_webui.py`：**51 项**（新增 4 项：模块级方法表已声明、独立通道方法表可解析、
  未知路径不拦截、独立通道已放宽 body 上限；桩的 `error_response` 兼容 `status_code` 关键字）。
- `tests/test_llm_tool_docstrings.py`：全部工具参数 schema 可解析。
- 修复过程中另发现并修掉两处**测试自身**问题：`CharacterStore` 类名引用写错、
  测试桩 `error_response` 不接受关键字参数。

## v5.18.1（修复：同名锚点被 `add` 追加成重复记录——第二条永远隐形）

排查「一个角色能否有多个锚点」时发现的坑：`/角色 锚点 add` 与 `comfyui_character` 的
`add_anchor` 都是**纯 INSERT**，同名再 add 会多出一条同名锚点记录；而所有按名查找
（`get_anchor(name)`、注入时的锚点名匹配）都只取**第一条** → 第二条永远隐形，
用户以为「改了泳装那套」，实际改出来的是一条查不到的死记录。

修复：指令与工具两条路径的 `add_anchor` 均改为**同名即更新**（与 WebUI/`save` 既有语义一致）：
命中同名时走 `update_anchor`，并在回复里说明「已有同名锚点，已改为更新」。
store 层的 `add_anchor` 保持纯插入（数据层不做隐式覆盖）。

测试：`tests/test_character.py` 增至 **52 项**——新增「一个角色可有多个锚点」
「按名取锚点」「不传名取主锚点」「用户提锚点名→选中该锚点」「未提锚点名→用主锚点」
「锚点名只在提示词里/用户原话优先」6 项，把多锚点选择链路锁死。

## v5.18.0（角色卡片 M3：参考图落地与打标 + 联网补全候选标签 + 双通道接口/前端）

交付 `docs/TODO-角色卡片.md` 的 **M3**（最后一期）：参考图与联网补全。

**参考图（内容寻址落地）**

- `character_store.py`：新增 `characters_dir()/refs_dir()`（`data_dir/characters/<名安全化>_<id>/`）、
  `store_ref_bytes()`（**内容寻址**：文件名 `sha256[:16].ext`，同角色同图自动去重）、
  `store_ref_from_path()`、`get_ref()/update_ref_nsfw()/delete_ref()`（删除记录；文件仅当无其它记录
  引用同路径时才删）；`list_refs()` 增加 `exists` 标记（文件被外部删除时前端可提示）；
  **删角色卡会连带清理其参考图目录**（此前只删库记录、文件留在盘上）。
- `character.py:land_ref()`：写文件 → **NSFW 打标**（复用 `nsfw_detector` + 图库阈值，检测不可用时
  记 -1 不阻断）→ 落库；来源为 http(s) 时受 `character_card.allow_web_fetch` 约束（关闭即拒绝）。
- 上传体积上限 12MB。

**联网补全（走已有链路，不抓 danbooru 官网）**

- `character.py:suggest_anchor()`：用插件既有的 danbooru 标签服务（`_build_danbooru()`，
  本机/自建）查候选标签，返回 `{ok, query, tags, source}`；服务未启用时给出明确指引。
  **只产出候选，人工确认后再落库**（符合设计文档「避免脏数据污染出图」）。
- 经核实 AstrBot 4.28.1 内置 `web_search_*` 系列工具（tavily/baidu/bocha/brave/firecrawl/exa/
  anysearch）供主 LLM 使用，插件不能直接调用——因此 docstring 引导模型：`suggest` 不可用时
  可自行联网查角色资料、整理成标签，让用户确认后落库（解决设计文档待确认项 6）。

**入口**

- `/角色 参考图 列表|记住|删`（`记住` 配合消息附图，走 `_extract_images`）；`/角色 补全 <角色> [作品]`。
- `comfyui_character` 工具新增 4 个 action：`list_refs` / `add_ref`（ref_url 支持本机路径与直链）/
  `delete_ref` / `suggest`；`list_refs` 的返回里带**本地路径**，可直接作为 `comfyui_draw` 的 `image`
  用于图生图（参考图的用途②，按设计「不做自动图生图」保持人工触发）。
- WebUI 双通道新增 5 个 handler：`character/ref/upload`（JSON base64 或 raw+头，**兼容缺失
  content-type 的 JSON body**）、`character/ref/image`（缩略图 data URL）、`character/ref/delete`、
  `character/ref/from_gallery`（从图库复制，免重复上传）、`character/suggest`；
  列表/详情接口带出 `refs`。
- 前端 `CharacterView.vue`：列表新增「参考图」列；详情抽屉新增参考图区块（上传多张 / 从图库导入 /
  缩略图网格 / NSFW 标注 / 删除）；锚点区新增「🔎 从标签服务补全」→ 候选弹窗 → 一键新建锚点。
- 顺带重构：抽出 `_thumb_data_url_sync()`（`lora_image` 与新接口共用，去掉重复 25 行）。

**测试**（uv 拉真实 Python）

- `tests/test_character.py` 增至 **46 项**：新增参考图落地/目录命名/sha 记录/同图去重/列表存在性/
  `land_ref` 去重/`allow_web_fetch` 拒绝与放行/记录来源 url/删除记录与文件/删角色连带目录。
- `tests/test_character_webui.py` 增至 **47 项**：新增 JSON 上传（含 dataURL 前缀）、raw+头上传、
  缺 `character_id` 报错、缺 content-type 兜底、缩略图 data URL、详情带 refs、从图库导入、删除、
  补全接口（含来源标注与缺参报错），路由自检扩到 14 个 `/character/*` 端点。
- 期间修掉两处测试自身问题（用例用了刚存过的同图命中内容寻址去重；把 JSON 传给了 `json()` 而
  handler 读的是 `body()`），非产品缺陷。

## v5.17.0（角色卡片 M2：WebUI 管理页面（双通道）+ 接口层回归测试）

交付 `docs/TODO-角色卡片.md` 的 **M2**：在 WebUI 里可视化管理角色卡片（M1 只能靠指令/对话改）。

后端（**双通道都做了**，共用同一批 handler——用户主力是独立 WebUI，这条不能漏）：

- `webui_api.py`：新增 9 个 handler 并注册路由 —— `character_list` / `character_detail` /
  `character_save` / `character_delete` / `character_anchor_save` / `character_anchor_delete` /
  `character_anchor_primary` / `character_export` / `character_import`。
  列表接口直接带全锚点（角色数量少，省一次请求）；导出/导入复用 store 的 `export_all/import_all`。
- `standalone_webui.py`：`_dispatch` 增加 `/character/*` 分支，新增 `_api_character()` 适配器
  （与 `_api_story` 同一套写法：`_AioReqAdapter` + `_request_lock` 临时替换 `webui_api.request`），
  因此内嵌页与独立 WebUI 行为完全一致。

前端：

- 新增 `webui-src/src/views/CharacterView.vue`：统计卡（角色/锚点/已绑定人格/关联 LoRA）、搜索、
  新建角色（含首个锚点）、列表（别名/绑定人格/作品/关联 LoRA/锚点摘要）、详情抽屉
  （角色字段编辑 + 锚点列表：编辑 / 设为主锚点 / 删除 + 新增锚点）、锚点弹窗
  （名称/类型/标签串/负向/权重 1~1.5/覆盖 LoRA/抑制触发词）、导出 JSON（浏览器下载）与导入 JSON（粘贴）。
- 路由与**两处导航**同步：`router/index.ts` 注册 `/character`；`App.vue` 的 PC 侧栏 menuOptions
  与 `router/nav.ts` 的 NAV_ITEMS（移动端抽屉）各加一项「角色卡」。
  （注意：本仓库 PC 侧栏与移动端导航是两份独立清单，新增页面必须都改。）

接口健壮性修正（由新测试暴露）：`character_anchor_save` 的**编辑路径**此前也强制要求
`character_id`，只传锚点 `id` 会误报「没找到该角色」；现改为按锚点 id 定位即可
（并在 `CharacterStore` 补公开方法 `get_anchor_by_id()`，不再从 handler 里碰私有连接）。

新增回归测试 `tests/test_character_webui.py`（30 项断言，**不依赖 AstrBot 运行时**：
用桩模块顶掉 `astrbot.api.web` 后直接实例化 `WebUIApi` 调用 handler）：
空库列表 → 建卡+锚点 → 列表/详情 → 编辑角色（别名串/停用）→ 加锚点/改锚点/设主锚点 →
删锚点（主锚点顺延）→ 导出/导入（含非法数据报错）→ 删角色连带锚点 →
**路由注册自检**（9 个 `/character/*` 路由 + 独立 WebUI 分派与适配器存在）。
运行：`uv run --no-project --python 3.12 python tests/test_character_webui.py`（30 通过 / 0 失败）。

回归确认（uv 拉真实 Python）：`tests/test_character.py` 35 通过、`tests/test_llm_tool_docstrings.py` 全部通过。

M3（参考图落地与联网补全）仍未做，见设计文档。

## v5.16.1（热修：「你和XX的合照」命中不了人格绑定卡——自称正则中文语序写反 + 新增常驻回归测试）

现象：v5.16.0 的角色卡片里，`_SELF_RE`（判断用户是否在说「你」= bot 人格）把常见话术写成了
**「和你」**，而用户实际说的是**「你和」**（「画一张**你和**薄荷的合照」）——正是本功能的旗舰用例，
结果自称识别失败、当前人格绑定卡不参与命中，用户仍要手动说出角色名才行。

根因：中文语序疏漏（`你和薄荷` 的子串是「你和」，不是「和你」）。v5.16.0 只靠 Node 移植测试
渲染逻辑，**没测到命中链路**；本版用 uv 拉起真实 Python 跑真实代码才暴露出来。

修复：

- `_SELF_RE` 补上「你和 / 你与」（并保留「和你 / 跟你」），加注释说明该坑。
- **新增常驻回归测试 `tests/test_character.py`**（35 项断言，纯标准库、可直接跑）：
  建卡/锚点、名字/别名/人格匹配、命中顺序、点名锚点优先、「你」→ 人格绑定卡（本次防回归点）、
  单/多角色注入渲染（计数标签、权重分组、剥掉模型自带分组、画质前缀置顶、组内不带计数标签、
  负向合并、关联 LoRA）、三个开关行为、更新/主锚点/删除/导出导入。
  运行：`uv run --no-project --python 3.12 python tests/test_character.py`（35 通过 / 0 失败）。

顺带说明（本机环境）：此前我一直以为这台机器没有 Python（`python` 是商店空壳、`py` 不存在），
忽略了 **uv**。现改用 `uv run --no-project --python 3.12` 拉起临时环境，已跑通：
`compileall` 语法自检、`tests/test_llm_tool_docstrings.py`（10 个工具全通过，含新工具
`comfyui_character` 12 参数）、`tests/test_character.py`。另：`tests/test_logic.py` 在
`test_lora_inject_separated` 处失败，经核对 **与本次改动无关**（`workflow_builder.py` 最后修改
于 v5.12.1，属既有陈旧断言），待后续单独核对。

## v5.16.0（新功能：角色卡片 M1——角色/锚点持久化、对话设定、命中即注入、多人自动分组）

需求（用户在「一直画错角色」的连续反馈后确认）：为具体角色建立可持久化、可经**对话设定**的绘图资料库，
让"这个角色长什么样"从模型的即兴发挥变成插件的确定性注入。设计见 `docs/TODO-角色卡片.md`。
本版交付 **M1**：数据层 + 对话设定 + 单角色注入 + **多人自动分组**（用户选定一起做）。

新增模块（**注意仓库硬约束**：已同步进 `build_zip.ps1` 的 `$includeList` 与 `main.py` 的
`importlib.reload` 列表，否则打包丢文件 / 热更后仍跑旧代码）：

- **`character_store.py`**（数据层，独立 SQLite `data_dir/character.db`）：
  - `characters`（角色名/别名/绑定人格/作品/关联 LoRA/主锚点）、
    `character_anchors`（**一个角色可有多套锚点**：正/负标签串、权重、可选覆盖 LoRA、是否抑制全局触发词）、
    `character_refs`（参考图，M1 先打通读写，阶段三用）。
  - CRUD + `match_characters()`（按角色名/别名在文本里扫命中，按出现位置排序）、
    `find_by_persona()`（「画你」链路）、`get_anchor/list_anchors/set_primary_anchor`、
    `export_all/import_all`（备份迁移）。沿用既有 store 范式（WAL + CREATE IF NOT EXISTS + 缺列 ALTER）。
- **`character.py`**（逻辑层）：
  - `resolve_persona_name()`：取当前会话最终生效人格（AstrBot 4.27.4 的
    `context.persona_manager.resolve_selected_persona()`，回退 `get_default_persona_v3(umo)`）；
  - `resolve_hits()`：扫用户原话 + 提示词命中角色卡，并叠加「你/你的自拍」→ **当前人格绑定卡**；
    锚点选择优先用户点名的锚点（「薄荷泳装」），否则主锚点；
  - `inject()`：**单角色**→锚点标签追加进正向提示词（已存在不重复）；
    **多角色**→计数标签（按锚点里的 1girl/1boy 推断 `2girls`/`1girl 1boy`）+ 每角色一个
    `(标签:权重:1.1~1.3)` 分组，并**剥掉模型自己写的权重分组**（它每轮重新发明的那套外观）；
    画质前缀提到最前；锚点负向合并进负向提示词。

接入与入口：

- **`_do_draw` 注入**（覆盖 AI 对话 / 指令 / 伴侣插件所有入口）：未命中不改任何行为；
  命中的卡片关联 LoRA 并入 `lora_map`；`_fixed_prompt`（工作流固定提示词）跳过注入。
- **`/角色` 指令**：`列表 / 看 <名> / 记住 <名> <标签串> [--别名 --作品 --人格 --lora --锚点] /
  改 <名> 字段=值 / 锚点 add|set|use|del / 删 <名>`；写操作受 `allow_user_edit` 控制（关闭时仅管理员）。
- **`comfyui_character` LLM 工具**（10 个 action：list/get/save/update/delete/add_anchor/
  update_anchor/delete_anchor/set_primary_anchor/bind_persona）：让用户**用对话即可设定角色与锚点**
  （「记住小叽的样子是…」「小叽换成蓝发」「给薄荷加一套泳装锚点」）；已进 `required_map`
  与 `tests/test_llm_tool_docstrings.py` 的 `REQUIRED`。
- `comfyui_draw` docstring 新增「角色卡片（最高优先级来源）」：命中卡片时不必再凭记忆写外观，
  也不必重复查 danbooru 角色 tag；用户给出/修正设定时应调 `comfyui_character` 落库。
- 多人分组拦截让路：命中 ≥2 张角色卡时跳过 v5.14.4 的拦截（改由插件注入规范分组）。

配置（`_conf_schema.json` 新增 `character_card` 块，并在 `ConfigView.vue` 新增「角色卡片」分区）：
`enabled` / `auto_bind_persona` / `auto_inject` / `auto_group_multi` / `default_weight` /
`allow_user_edit` / `allow_web_fetch`（预留）。

验证（本机无可用 Python，改用 Node 移植渲染逻辑跑 9 组用例，**首轮就抓到两个 bug 并修掉**）：

| 用例 | 结果 |
| --- | --- |
| 单角色追加 / 已存在标签不重复 | ✓ |
| 双角色 + 模型自带分组 | 模型分组被剥掉，改由卡片分组；计数 `2girls` ✓ |
| 双角色平铺标签 | 保留场景标签、去掉重复计数标签 ✓ |
| 一男一女 / 三女 | `1girl 1boy` / `3girls` 推断正确 ✓ |
| 负向合并 / 关闭自动分组 | ✓ |
| **首轮 bug**：分组内混入 `1girl` | 已修：组内剔除计数标签（计数只由全局标签表达） |
| **首轮 bug**：`masterpiece` 被挤到分组之后 | 已修：画质前缀置顶 |
| `strip_weight_groups` 边界 | 嵌套括号 `esper zero f (neverness to everness)` 保留 ✓ |

未交付（M2/M3，见设计文档）：WebUI 角色卡片页面（列表/编辑/删除）、参考图落地与联网补全。

## v5.15.1（真根因：`enable_comic_llm` 从未写进配置 schema，导致「对话画表情包」的自动造词路由永远不执行）

现象（用户澄清）：**用的是 LLM 对话**让 AI 画表情包（不是指令），一直画错、第二段仍是固定槽位模板。
v5.15.0 修的是指令路径，对这条路径无效。

根因（两层）：

- **该开关根本没进 `_conf_schema.json`**：`enable_comic_llm` 只写在代码/SKILL/CHANGELOG 里，
  而 AstrBot 只加载 schema 声明过的键 → `self._cfg("enable_comic_llm", False)` **恒为 False**。
  于是：`comfyui_comic` / `comfyui_meme_img` 工具**永远直接拒绝**；`llm_draw` 的自然语言
  表情包自动路由（意图命中 / 点名漫画工作流造词）**整段被跳过**。
  用户对话画表情包时只能走 `comfyui_draw` → 无造词 → 节点 B 沿用工作流写死的默认模板
  （= 用户看到的「固定槽位、一直画错」）。这个键自 v5.11.8 引入起就不可配置，等于功能长期失效。
- **开关关掉会造成「必然坏」的路径**：AI 若显式点名漫画工作流却因为开关跳过造词，
  出图必然用默认模板 → 应当无条件造词。

修复：

- `_conf_schema.json` 新增 `enable_comic_llm`（bool，**默认 true**，含详细 hint），
  并在 `ConfigView.vue` 的 GROUP_META「AI 对话与 LLM」分区登记（否则掉「其他」分区）。
- 三处读取默认值 `False → True`：`llm_comic`、`llm_meme_img`、`llm_draw` 路由开关。
- **路由条件重构**（`main.py`）：只要 AI **显式点名漫画工作流**（`workflow_kind == "comic"`）就
  **无条件造词**；「意图命中表情包/漫画」才受开关控制（关闭时退回原行为）。
- docstring / SKILL.md 同步：`comfyui_comic`、`comfyui_meme_img` 由「默认关闭」改为「默认开启」，
  并明确「要带字梗图优先用 comfyui_comic；它不可用时可用 comfyui_draw + 显式漫画工作流
  （插件会强制两段），但绝不要把气泡文字写进 prompt」。

验收：对 AI 说「画个表情包，鲸鱼娘在敲键盘说摸鱼中」→ 日志应出现
`【路由】 漫画工作流「表情包」强制造词` 与 `【路由】 漫画两段提示词生成：绘图=有, boogu=有`，
且 `【boogu】 指令 → 节点 N（M 字）`，不再是「本次未生成指令（沿用工作流默认）」。

## v5.15.0（表情包统一走「两段提示词」：命令入口不再吃固定槽位模板 + boogu 指令随图入库并在大图详情展示）

现象（用户反馈两条）：

1. **表情包还在用固定槽位**——明明是两段提示词（画面 + 加字指令），结果第二段（气泡/文字）走的是
   写死的 `prompt_slots` 模板，不是现编的 boogu 指令。
2. **图库大图详情没有展示 boogu 提示词**。

根因（代码证据链）：

- `/表情包`（直填）根本不调 LLM，只把 `::` 后的文字按 `prompt_slots` 的 vars 映射，然后
  `inject_slots` 用**写死的模板**渲染（`render_slot_template`）= 固定槽位。
- `/表情包llm` 调的是**旧的** `comic_build_prompts_llm`，它产出的键是 `boogu_{节点id}`；
  而 `_do_draw` 注入侧只读 `slot_values["boogu"]` → **键名不匹配**，指令被静默丢弃，
  节点 B 一直吃工作流 JSON 里写死的默认模板（日志摘要侧早就兼容两种键名，注入侧漏了）。
- 只有 LLM 工具 `comfyui_comic` / `comfyui_meme_img` 与 `llm_draw` 自动路由走了真两段。
- boogu 指令只存在于 `_do_draw` 局部变量与日志里，**从未写入归档字段**（ComfyUI 主归档连 `extra` 都没传），
  所以图库详情自然没有。
- 顺带发现真 bug：`main.py` 摘要里调用 `self._render_nl_slot(...)`，而该函数只是 `comic.py` 的
  模块级函数（无 self 包装）→ nl 槽位一旦出现就 `AttributeError`。

修复：

- **注入侧键名兼容**：`_do_draw` 依次读 `slot_values["boogu"]` → `slot_values["boogu_{节点id}"]`，
  旧命令路径的指令不再被丢弃（这一条单独就让 `/表情包llm` 立刻恢复两段）。
- **`/表情包`·`/图生表情包` 直填 → boogu 指令**：新增 `comic.build_direct_boogu()`，把 `::` 文字段
  按 vars 顺序经 nl 槽位链路（样式目录 / 「样式名:文字」/ 一致性锁+风格锁）拼成自然语言加字指令，
  写 `slot_values["boogu"]`；工作流未配 `boogu_node` 时仍回退旧槽位（向后兼容）。
- **`/表情包llm`·`/图生表情包llm` 切到两段造词器**：配了 `boogu_node` 时改用
  `comic_write_prompts_llm`（一次产出 draw + boogu），不再走旧槽位清单；旧工作流仍走
  `comic_build_prompts_llm`。为不丢能力，给 `comic_write_prompts_llm` **增加了 LoRA 识别**
  （带库清单、返回规范名 `loras`），命令入口继续支持「用XX lora」。
- **修 `self._render_nl_slot` → `comic._render_nl_slot(self, ...)`**。
- **boogu 指令随图入库**：`_do_draw` 留存 `_boogu_record = {"node", "text"}`，
  ComfyUI 主归档传 `extra={"boogu": ...}`（复用既有 `extra` JSON 列，**无需改表/迁移**）。
- **前端大图详情展示**（`ImageViewer.vue`）：新增「boogu 加字指令（第二段提示词 · 节点 N）」区块，
  侧栏与详情弹窗各一处；解析 `extra.boogu`（兼容字符串/对象）。
- 文档：`/表情包`、`comfyui_comic` 的说明同步为「boogu_node 两段（旧 prompt_slots 兼容）」。

验收：`/表情包 画面::摸鱼中` 出图后，日志应出现「直填→boogu 指令（两段模式）」与
`【boogu】 指令 → 节点 11（N 字）`，不再出现「本次未生成指令（沿用工作流默认）」；
图库大图详情能看到 boogu 指令原文。

## v5.14.5（anima 自然语言「元描述」短语权重剔除 + 提示词规范新增「只写真实 danbooru 标签」）

现象（用户提问）提示词里出现 `(two different hair colors:1.3)`、`(white hair and teal hair:1.2)`
这类短语，用户质疑「有必要吗？会误导吧」。

定性：**有害无益**，且来源是模型（不是插件生成）：

- danbooru 并不存在 `two different hair colors` 这个 tag，正确写法是 `two-tone hair` /
  `multicolored hair` / `streaked hair`（或干脆写各角色自己的发色标签）；
- 更糟的是它带了 `:1.3` 权重——**放大一个无效短语**，对标签系底模是噪音，还可能诱导模型
  把「两种发色」画到同一个角色头上（染发/渐变感）；
- 根因之一是插件**只翻译含中文的片段、英文标签完全不校验**，所以这类自然语言英文短语能一路
  畅通进 prompt（这一事实此前没写进 docstring，模型并不知道写错没人拦）。

修复：

- 后端 `_sanitize_prompt_syntax` 新增第 4 步（仅 anima 标签系工作流）：识别「含连接词的括号组」
  （`different|various|multiple|and|with|or|between|that|which`）并**只剔除其权重、保留文本**
  （不删内容、可逆可查），同时打日志 `【提示词体检】`。已实测边界：`blue eyes` / `long hair` /
  `looking at viewer` 保留；含嵌套括号的真分组（`esper zero f (neverness to everness), …:1.2`、
  `mint_(nte):1.2`）不受影响。
- docstring 提示词规范新增：anima 系「只写真实存在的 danbooru 标签」+ 反面例子 + 正确 tag 写法，
  并明确写出「**英文标签不会被翻译或校验**，写错没有兜底」。

## v5.14.4（多人提示词「标签式分行」自动归一 + 分组校验扩展到多人声明 + 铁律级「必先查 LoRA」）

现象（用户反馈两条）：

1. **多人提示词不遵循分组规则**：模型改写成另一种伪分组——「标签式分行 + 每个标签单独加权」：

   ```
   masterpiece, best quality, 2girls, selfie,
   girl A (left): (1girl:1.2), (long white hair:1.1), (fluffy twintails:1.1), (cat ears:1.1), ...
   girl B (right): (1girl:1.2), (mint_(nte):1.2), (teal hair:1.2), ...
   (cheek to cheek:1.2), hands making heart together, ...
   ```

   既没有任何真正的角色分组（特征必然互串），自然语言标签 `girl A (left):` 还会变成垃圾 token；
   而 v5.14.0 的宽检测（只找 `:数字)` 结构）被这种写法骗过，没有触发拦截。

2. **模型不主动找 LoRA**：用户点名角色时不先查 `comfyui_loras`，要被催「你没用 lora」才去查。

修复：

- **新增归一器 `_normalize_labeled_multi_char`**（`main.py`）：按行识别「标签: 标签串」块
  （标签须像角色标签：不以 `(` 开头、不含权重语法、含中文/空格/以 girl|boy|… 开头），
  把每块标签解包合并成一个真分组 `(tag1, tag2, …:1.2)`（权重取块内最大值并夹到 1.1~1.3），
  丢弃自然语言标签与块内计数标签；块前的非标签行作前缀、块后作后缀；缺计数标签时按标签行里的
  boy/girl 补 `2girls`/`1girl 1boy`/`2boys`，并插入到画质前缀之后（不是插到 `masterpiece` 前面）。
  归一成功即视为结构合格（分组可能只有一个标签，会被「多标签分组」计数判为 0，故单独放行，
  避免 v5.14.1 那种「归一成功却被自己拦下」的自相矛盾）。
- **分组校验升级**：新增 `_count_weight_groups`（括号配对扫描，组内需 ≥1 个顶层逗号才算真分组，
  天然兼容 `esper zero f (neverness to everness)` 这类嵌套 tag，也不被一个个单独加权的伪分组骗过）；
  触发条件从「≥2 个角色 LoRA」扩展为「≥2 个角色 LoRA **或** 提示词声明了多人（2girls 等）」——
  这次翻车正是「1 个角色 LoRA + 1 个人格角色」，旧条件根本不会触发校验。
- **平台守卫**：NAI / OpenAI 类平台不用 A1111 权重语法，归一与校验整体跳过。
- **docstring**：新增铁律第 5 条「点名角色/作品/画风 = 必先查 comfyui_loras（多人每个角色各查一次），
  不许跳过、不许等用户催」；多人规则第 2 条封死「标签式分行 + 每标签单独加权」写法。

验证（已用 Node 移植算法跑 8 组用例，非 Python 环境）：

| 用例 | 结果 |
| --- | --- |
| 用户翻车案例 | 2 块 → 2 个真分组，`1girl` 被剔除、自然语言标签被丢弃 ✓ |
| 嵌套括号 tag（`lacrimosa \\(nte\\)`） | 转义完整保留 ✓ |
| 缺计数标签 | 自动补 `2girls` 且排在 `masterpiece` 之后 ✓ |
| 一男一女（`boy A:` / `girl B:`） | 自动补 `1girl 1boy`（首版误补 2girls，已修：性别看标签行）✓ |
| 已规范的单行分组写法 | 原样不动 ✓ |
| 单人 `appearance:` 行 | 不误判（块数 <2）✓ |
| 平铺多人（无标签无分组） | 交拦截处理 ✓ |

## v5.14.3（修复：「画你和薄荷的合照」不再检索 bot 自身的绘图锚点——docstring 增补 bot 自身入画规则）

现象（用户反馈）：「画一张你和薄荷的合照」中「你」指 bot 人格角色（如 小叽）。此前模型会去
知识库/记忆库检索该角色的绘图提示词/锚点触发词（小叽、猫耳娘、白发双马尾那套），现在不查了，
直接凭空造形象。

根因：连续几轮的规则收紧（「沿用本会话用过的同一套」「常规出图无需读取技能文件」）把模型带偏——
会话内没有该角色的先例时，旧规则没有任何一条要求去检索锚点，模型便省掉检索、凭常识编外观。

修复（`comfyui_draw` docstring 两处）：

- 新增「★bot 自身入画」规则：「你」= bot 人格角色，其外观锚点不在模型常识里、也常不在会话
  上文里——必须先静默检索（①记忆/知识库检索类工具，搜「<人格名> 绘图提示词/触发词/外观锚点」；
  ②会话内此前画该角色的提示词），拿到后原样用于该角色（多人合照时放进对应分组括号）并逐字沿用；
  两处都查不到时如实告知用户缺锚点，绝不凭常识编造 bot 形象；
- 「全程静默」前置查询白名单同步补上「记忆或知识库检索（bot 自身入画时必查）」，
  避免模型把"少说话"理解成"少查"。

## v5.14.2（双角色 LoRA 串味第三刀：分组通过后仍同脸/串装——多人分组必须补辨识外观标签）

现象（用户实测）：拦截修好后分组格式已正确，但出图仍是「两个人头都是薄荷、衣服鞋子都是鉴定师」：
`2girls, (esper zero f \(neverness to everness\), zero_nte:1.2), (mint_(nte), teal hair, long hair,
red eyes, cat ears:1.2), standing side by side, ...`

根因（两层）：

- **本质限制**：两个角色 LoRA 是同时、全局作用于整张图的——LoRA 不认 prompt 分组，权重分组
  只是辅助拉扯。两个 LoRA 同时推每个生成的人向各自角色靠，猫耳特征强的薄荷把两个人的头都拉走；
  而「鉴定师」的分组里除了触发词**什么都没有**，服装没人管就落到鉴定师 LoRA 的默认装。
- **规则埋坑**：v5.13.9/v5.14.0 的规则写的是「用了角色 LoRA 绝不补外貌」——这条在**单人**场景
  正确（避免与 LoRA 打架），但在**多人都用角色 LoRA** 场景是错的：鉴定师分组里零外观词，
  等于没给模型任何把该角色钉在组里的抓手。

修复（规则修正，docstring + 拦截指导 + SKILL.md 三处同步）：

- 「不补外貌」限定为**单人**用角色 LoRA 的场景；
- **多人都用角色 LoRA** 时：每个角色的分组里必须再写 2~4 个该角色最有辨识度的外观标签
  （发色/瞳色/兽耳/角等）与本图服装，把角色钉在组内；
- SKILL.md 多人章节同步，并说明本质限制：要彻底避免串染需 Regional Prompter 类区域控制
  （本插件暂未支持）或分开生成再合成；单人场景不受影响。

效果预期：同场景的合格提示词形如
`2girls, (esper zero f \(neverness to everness\), zero_nte, grey hair, blue eyes, black cropped jacket:1.2),
(mint_(nte), teal hair, long hair, red eyes, cat ears, black corset:1.2), standing side by side, ...`。

## v5.14.1（紧急修复：多角色拦截正则误杀正确分组——括号内嵌套括号导致匹配失败）

现象（用户日志实测）：「画一张异环鉴定师和薄荷站一起的图」，模型第 2 次重试就已经写出了
完全正确的分组提示词：

```
2girls, (esper zero f (neverness to everness), zero_nte:1.2), (mint_(nte), cat ears:1.2), ...
```

但仍被 v5.14.0 的多角色拦截连拒 5 次（每次间隔仅数秒），模型最终放弃并向用户道歉「卡在分组校验上」。

根因：分组检测正则 `\([^()]{2,240}:[01]?\.\d{1,2}\)` 用 `[^()]` 表示括号内内容——
**不允许括号内再出现括号**。而 danbooru 角色 tag 恰恰带嵌套括号（作品名 `esper zero f
(neverness to everness)`、`mint_(nte)`），权重分组里一嵌角色 tag 就匹配失败，
正确的分组被误判为「无分组」。检测正则与提示词本身的嵌套结构冲突，属于 v5.14.0 的实现错误。

修复：判定逻辑改为只匹配「权重语法尾部」特征 `:\s*\d+(?:\.\d+)?\s*\)`（如 `:1.2)`、`:0.8)`、`:1)`），
不再关心括号内有什么——天然兼容任意嵌套，也不会被普通标签文本误触发（普通 tag 不含 `:数字)` 结构）。

验证：用带嵌套括号的分组提示词（`(esper zero f (neverness to everness), zero_nte:1.2)`）触发，
日志不应再出现「多角色拦截」。

## v5.14.0（多人串味第二刀：后端确定性兜底——多角色无分组硬拦截、角色触发词不全局追加、跨后端语法垃圾清理）

现象（用户反馈，v5.13.9 后仍翻车）：「画一张异环鉴定师和薄荷站一起的图」（库内两人各有角色 LoRA），
结果提示词依旧全平铺无分组，且混入大量垃圾语法：

```
..., 2girls, zero_nte, short grey hair, ..., mint_(nte), teal hair, ..., cat ears, ...,
standing side by side, ..., @4x0style, @NJSW33T, <lora:esper_zero_f-...:1>, esper zero f (neverness to everness)
```

后果：薄荷的猫耳跑到鉴定师头上；用户没设定衣服，两人都穿了鉴定师的默认服装；
还混入 A1111 的 `<lora:...>`、NAI 的 `@xxx`、Pony 的 `score_9` 三种跨后端垃圾语法。

结论：v5.13.9 只改 docstring 不够——弱模型不会稳定遵守，**必须后端兜底**。本次全部为确定性逻辑（不依赖模型自觉）：

- **多角色无分组硬拦截**（`llm_draw` 入口）：启用 ≥2 个「角色」分类 LoRA 且提示词不含
  `(标签:权重)` 分组时，直接返回指导文本要求模型重写（附上各角色 LoRA 触发词、正确的分组格式示例），
  本轮尚未出图、不消耗出图闸门，模型带新 prompt 重调即可；
- **多角色模式触发词不全局追加**（`_do_draw`）：≥2 个角色 LoRA 同时启用时，它们的触发词
  **绝不**走「全局追加」（全局追加=必然互相串味，正是猫耳串到鉴定师头上的机制）；已由 LLM 写进
  各角色分组的词走原有「已存在不重复追加」；LLM 经 trigger_words 参数增补的角色触发词同样过滤；
  非「角色」分类 LoRA（风格等）的全量触发词追加行为不变；
- **跨后端语法垃圾清理**（`_sanitize_prompt_syntax`，`_do_draw` 在 LLM 翻译/整理之前执行）：
  ①剔 `<lora:...>`（A1111 语法，ComfyUI 走 LoRA 节点注入，写进 prompt 是死 token）；
  ②剔 `@xxx`（NAI 画师串专属；若该词是本次相关 LoRA 已配置的正式触发词则保留，防误杀
  部分用 @ 触发词的风格 LoRA）；③anima 工作流剔 `score_9 / score_8_up / score_7_up`
  （Pony 质量词，docstring 已禁但弱模型照犯）。清理后归并连续逗号。

docstring 同步：多人规则第 4 条更新为「@、<lora:>、score_9 插件会自动剔除，写了也白写；
启用 2 个以上角色 LoRA 时无分组会被拦截重写」。

版本号说明：本版为多人绘图链路的结构性加固（拦截/清理两层新机制），按 Y 进位取 v5.14.0。

## v5.13.9（修复：多人绘图不遵循分组规则导致融脸串味——多人规则精简版内嵌进 comfyui_draw docstring）

现象（用户反馈）：画两人（海滩亲吻场景）时特征互相串——左边角色长出右边角色的东西、反之亦然。
拿到的一段实际生成提示词几乎全面违反多人规则：

- 用自然语言句式 `Left girl Sakiri (...): short white hair, ...` / `Right girl ...` 分角色描述，
  **完全没有 `(标签:1.2)` 权重分组**——权重分组是把特征绑定到个体的唯一手段（SKILL.md「画多人」
  章节的核心规则），没有它必然融脸/串味；
- 整段自然语言而非英文 danbooru 标签（`close-up portrait of two girls on a sunny summer beach`…）；
- 角色 tag `lacrimosa \(nte\)` 孤挂在整段末尾全局位置、不进任何分组，另一角色则什么都没有；
- 出现 `@style_name, @NJSW33T, @4x0style`——`@` 是 NovelAI 画师串专属语法，ComfyUI/Anima
  工作流不认、纯垃圾 token（`@style_name` 疑似某个 LoRA 配置里未填的占位符被 LLM 原样照抄）；
- 用了角色 LoRA 却把两人外貌全套重写（违反「有 LoRA 不补外貌」规则）。

根因：多人绘图规则只存在于技能文件 `skills/comfyui-draw/SKILL.md`，而 `comfyui_draw` docstring 写的是
「多角色/合照按需读技能文件」——主对话模型实际不去读，自由发挥写成自然语言。技能文件躺着没用上。

修复（`comfyui_draw` docstring，约束随工具 schema 每次调用都带上、不依赖模型读文件）：

- 新增「★★★多人/合照规则」精简版五条：①计数标签紧跟画质前缀（2girls…，绝不 solo）；
  ②【最重要】每角色一个英文标签权重分组 `(tags:1.2)`，角色 tag 也进自己的分组，
  绝不用 `Left girl XXX: 描述` 自然语言句式、绝不平铺混排，权重 1.1~1.3 不超 1.5；
  ③角色 LoRA 的触发词写进该角色自己的分组括号、且不再重复描写该角色外貌，只写本图要变的
  表情/服装/动作；④绝不用 `@` 语法、不照抄 `@style_name` 类占位符；⑤补互动/站位标签
  （side_by_side / kissing_cheek…），左右站位仅是软约束。
- 「常规出图无需读技能文件」说明同步更新：多人规则已内嵌，仅漫画/NAI 法典场景才需读技能。

给用户的排查提示：`@style_name` 不是插件生成的固定文案，是某个 LoRA（或触发词配置）里
没填的占位符原样进 prompt——建议检查工作流 LoRA 配置里是否有 trigger_words 写着 `@style_name` 的项。

## v5.13.8（修复：多轮连画角色漂移——LLM 传 trigger_words 不再整体替换自动触发词，docstring 增加角色外观锁定）

现象（用户反馈）：连续画了约 20 张后角色开始漂移——头发每张一种颜色、左右不分乱画角色、
画了几张又回到初始形象、中途「猫娘」设定直接变成「小猫」。

根因（日志实锤，两条叠加）：

- **LLM 传入的 `trigger_words` 整体替换了自动触发词**：`_do_draw` 旧逻辑是
  `trigger_words is not None` 时**只用** LLM 的列表、启用 LoRA 的触发词全量被压掉
  （`main.py` 触发词段 a 分支）。而主对话 LLM 每轮凭上下文记忆重新筛选传词，
  每轮的子集都不一样——漏掉的词（发色/兽耳/服饰等）随之消失。实测翻车日志里
  启用的 6 个 LoRA 全是风格 LoRA，它们的触发词就是被 LLM 传词压掉的。
- **主对话 LLM 每轮重写外观描述 + 无角色 LoRA**：角色身份全靠 LLM 手写的标签；
  「小叽」这类自定义角色名在 danbooru 词表里不存在（翻译后保留中文、对 CLIP 是无效
  token），身份锁定完全依赖每轮措辞——弱模型措辞漂移（猫耳娘→小猫、发色随手写）
  直接反映到画面上。danbooru 链路本身无责：`_translate_prompt` 只翻译含中文的段，
  英文段原样保留。

修复：

- 后端（`main.py` 触发词段）：`trigger_words` 从「LLM 列表整体替换」改为「**并集增补**」——
  启用 LoRA 的全量触发词**永不缺失**（①先收集全量），LLM 传入的额外词追加在后（②只增补）；
  LLM 传空串仍是「一个触发词都不要」的显式语义。换装/服饰冲突词的剔除本来就由插件的
  「换装自动过滤」（v5.10.46）按意图自动做，不再依赖 LLM 筛选，并集方案不影响换装场景。
- LLM 工具说明（`comfyui_draw` docstring）：
  - `trigger_words` 参数说明改为并集语义：默认绝不传；传入只做增补、不会被采纳为替换；
    冲突剔除由插件自动处理；
  - 新增「★★角色一致性」铁律：同一会话反复画同一角色时，外观标签（发色/发型/瞳色/兽耳/
    尾巴/服饰）必须逐字沿用之前用过的同一套，只改动作/场景/构图，绝不每轮重新发明外观；
    自定义角色名原样照写、绝不意译成别的动物/人物词。

遗留说明（不在本版范围内）：

- 「左右不分」（左右位置画反）是扩散模型固有缺陷，无区域控制能力，标签层面无法根治；
- 角色一致性的根治手段是**给角色建专属 LoRA** 并加入工作流 LoRA 配置——触发词固定、
  由插件全量自动追加，身份不再依赖 LLM 每轮手写。若「小叽」有训练好的 LoRA，建议启用。

## v5.13.7（修复：Anima 中文整段提示词被翻译成一个 tag——拆段不认全角逗号）

现象：连续画了约 20 张后，用户说「增加抬起一条大腿一词」，主对话 LLM 传入了一段完整中文画面描述
（『温柔亲密夜景甲板场景，猫耳灵体小叽与用户角色近距离深吻……浪漫夜晚』，全角逗号分隔），
但日志显示 `Anima 提示词翻译结果: kissing_object`、`正向提示词: kissing_object`——
整段场景描述被压缩成**一个** danbooru 标签，画面信息全丢（只剩 LoRA 触发词），出图完全错乱。

根因：`_split_prompt_segments` 只按**半角**逗号 `re.split(r"(,\s*)", ...)` 拆段；
本次 LLM 写的中文描述用的是**全角逗号 `，`**，整段被当成一个片段 →
danbooru 模式只对这一个片段发起**一次**查询，而标签服务（danbooru MCP 工具）一次只返回一个最优 tag
→ 整句只剩 `kissing_object`。
「每段中文各查一遍 danbooru、最后拼起来」的设计本身存在且正确（`_translate_prompt` 逐段并发翻译、
`_TRANSLATE_CACHE` 按段缓存），只是拆段环节没认全角标点，导致段数=1、设计退化失效。

修复（`main.py`）：

- `_split_prompt_segments`：分隔符从半角 `,` 扩展为 `[,，、;；]`（全角逗号/顿号/分号 + 半角逗号/分号），
  依旧以捕获组保留分隔符、按原顺序拼接。翻车案例的提示词拆后约 9 段，
  每段各自查一次标签再拼回（并发翻译 + 分段缓存不变）。
- `_translate_prompt` 最终输出把全角分隔符（`，`、`、`、`；`）归一为半角 `", "`——
  翻译产物是英文标签，CLIP 不认全角标点（会被当成普通 token），归一保证进提示词后正常分词。

验证方法：用含全角逗号的中文描述触发 anima 工作出图，日志应出现
`含中文片段=N 个（缓存命中=0，待翻译=N）`（N>1），且 `正向提示词:` 为多个英文标签而非单个；
用同一句再画一次应命中分段缓存（`缓存命中=N`）。

## v5.13.6（修复：没说明就一直图生图、工作流被偷偷换掉——移除提示词语义自动切换，新增会话工作流记忆）

现象（用户反馈三条）：

1. 「现在会出现一直用图生图工作流，没说明就不要图生图，一般用文生图」——纯文字请求反复被迫走图生图。
2. 「没指定工作流应该用默认的或者之前说过的（图生图不算）」——没点名工作流时的选择不可预期。
3. 「不要随便自己乱改工作流，比如说好的用『动漫』工作流，结果几轮之后突然变成了『真人』或者其他工作流」——
   会话内工作流不保持，几轮后悄悄漂移。

根因（两条，都在后端 + LLM 工具说明）：

- **提示词语义自动切换**：`_resolve_workflow` 在 LLM/第三方调用（`explicit_default=False`）且未指定工作流名时，
  会调 `_detect_style_from_prompt` 按提示词里的「真人/写实/照片」「动漫/二次元」等关键词自动换用
  `default_workflow_real` / `default_workflow`。LLM 写 prompt 时出现这些词是常态，于是同一会话里
  「说好用动漫、几轮后变成真人」（现象 3）；又因为真人工作流名常被 LLM 记成图生图相关，
  叠加现象 1 的观感。
- **LLM 自行传图生图参数**：`comfyui_draw` 的 docstring 对图生图判定约束不够硬，
  模型受对话历史影响（上一轮做过图生图、历史里出现过图）会自行传 `image` / `img2img_workflow`，
  后端按「强/弱信号」判定为图生图意图（现象 1、2）。

修复：

- 后端（`main.py`）：
  - **移除提示词语义自动切换**：删除 `_detect_style_from_prompt` 及 `_resolve_workflow` 里的
    「真人/动漫语义 → 对应默认工作流」分支。未指定工作流时绝不再根据 prompt 内容换工作流。
  - **新增会话工作流记忆**（`g_session_workflow` + `_remember_session_workflow` / `_get_session_workflow`）：
    用户（`/draw --wf`、触发词首 token）或 LLM（`workflow` 参数、`prompts` 项内 `workflow`）显式指定了
    **文生图**工作流时按会话记录；之后同一会话未指定工作流时优先沿用记忆，
    记忆里的工作流已删除/改名/停用则自动清除并回落全局默认。**图生图工作流绝不入记忆**（用户约定：
    「图生图不算」）；漫画（带 prompt_slots）工作流也不入记忆，避免后续普通绘图被带偏。
  - 三个入口接入记忆：`llm_draw`（工作流决策后）、`/draw`（`cmd_draw`）、触发词绘图（校验通过后）；
    `_do_draw` 调 `_resolve_workflow` 时传入 `session_id` 使伴侣等第三方路径同样受益。
- LLM 工具说明（`comfyui_draw` docstring，约束模型行为）：
  - 图生图判定改为「最重要，高频错误」级：**默认一律文生图**；只有当前这条消息真的附带/引用了图，
    或用户明确说「把这张图变成XX」才传 `image` / `img2img_workflow`；
    上一轮做过图生图、群里/历史里有图、用户只是文字要新图——都不算，绝不传这两个参数。
  - 工作流改为「不许乱换」：用户没点名就留空（插件自动沿用会话记忆或全局默认）；
    同一会话用户定过的工作流保持不变，绝不因提示词出现「真人/写实/动漫」字样就擅自换；
    只有用户明确要求换才传新的 `workflow`。
  - LoRA 底模匹配规则同步修正：旧文案「用户未指定工作流时，从列表里选一个底模完全一致的」会怂恿模型
    自作主张挑工作流 → 改为「一律留空；底模不一致插件会拒绝注入，如实告知用户、由用户决定」。

验证建议：设某工作流后用自然语言连续画几轮（prompt 里故意带「真人/动漫」字样），
日志里 `【绘图·解析】` 应出现「沿用本会话最近显式指定的文生图工作流」而不再出现
「提示词含『真人/写实』语义，选用真人工流」；纯文字请求日志应出现「文生图模式（未取图，无图生图意图）」。

## v5.13.5（修复：comfyui_draw / comfyui_comic 的工具参数全丢——docstring 的 Args 段格式非法）

现象：AstrBot 面板「函数工具」里 `comfyui_draw`、`comfyui_comic` 展开后显示「无参数」
（`comfyui_workflows` / `comfyui_platforms` 本就是无参只读查询，属正常）。
其中 `comfyui_draw` 参数为空意味着模型拿不到 prompt 等 19 个参数，对话生图实际长期处于半瘫状态。

根因（框架侧机制，已用与 AstrBot 同区间的 `docstring_parser` 纯 AST 复现，无需 AstrBot 环境）：
`@filter.llm_tool` **只靠 docstring** 生成工具 schema（`star_handler.py` → `docstring_parser.parse(func_doc)`），
而该调用用的是 `DocstringStyle.AUTO`——它依次尝试 REST / GOOGLE / NUMPYDOC / EPYDOC，
**把抛 ParseError 的风格静默跳过**，最后取「meta 项最多」的结果。于是 Args 段一旦不符合 Google 风格，
GOOGLE 解析失败被吞掉、回落到看不懂 `Args:` 的其他风格，最终返回 0 个参数：
工具照常注册、模型照常看得到，却没有任何参数，**不报错、不打日志**（所以坏了两个版本没人发现）。

Google 风格对 Args 段的硬性要求：段内每一行要么是 `name(type): 描述`，要么是缩进比参数行**更深**的续行；
与参数行同缩进的裸说明行（尤其含中文冒号 `：`）会让整段 Args 解析失败。

修复的三处：

- `comfyui_draw`（**自 v5.10.12 起失效**）：两行与参数同缩进的裸说明 → 下沉为上一参数的续行，
  语义上分别归入 `platform(string)` 与 `artist(string)` 的描述：
  - `★以上四个参数只作用于第三方平台生图…`（v5.10.12 引入，v5.11.11 改写为
    `★以上平台参数未传时回落平台配置默认值…`，两次都是裸行）；
  - `★走 NAI 且要「画风/画师串/…」等精确效果时：…`。
- `comfyui_comic`（**自 v5.11.11 起失效**）：
  - `image、denoise：本工具为文生，图生请用 comfyui_meme_img。`（中文冒号裸行）→ 从 Args 移除，
    改在 `Args:` 之前以普通说明行写「★本工具只能文生图：不要传 image / denoise」。
- 同类写法错误（不报错，但会生成假参数）：`width、height(number): 宽高…` 产出的参数名就是
  `width、height`，LLM 永远填不对 → 在 `comfyui_comic` / `comfyui_meme_img` 拆成 `width`、`height` 两条。

修复后实测参数数量：`comfyui_draw` 19 项、`comfyui_meme_img` 11 项、`comfyui_comic` 9 项，
9 个 LLM 工具的 Google 解析全部成功且与 AUTO（框架实际使用的）结果一致。

防复发：

- 新增 `tests/test_llm_tool_docstrings.py`：对每个 `@filter.llm_tool` 校验
  ① Google 风格可解析；② AUTO 结果与 Google 一致（不一致即已静默退化）；③ 参数名必须是函数签名里
  真实存在的参数（专防「两个参数写一行」）；④ 类型受支持；⑤ 必需参数不缺失。
  用法：`uv run --no-project --with "docstring-parser>=0.16" python tests/test_llm_tool_docstrings.py`
- `initialize()` 在补 `required` 的同时，检测「该有参数的工具却 properties 为空」，命中直接打
  ERROR 日志（此前这种失效是完全静默的）。

## v5.13.4（NAI 专属：`/画` 指令画师串规则——`--画师串名` / `--` / 不补默认）

需求：NAI 平台用指令画图时，此前会自动补「平台默认画师串 / 第一个启用的画师串预设」，用户想要指令完全掌控画师串。

- **NAI 指令绝不自动补默认画师串**（新规则）：
  - `/画 nai --画师串1 提示词` → 用「画师串1」预设（不用默认）；
  - `/画 nai -- 提示词` → 明确不用画师串；
  - `/画 nai 提示词`（不带 --）→ 也不用默认画师串。
- 实现：`cmd_draw_wf` 在解析出 NAI 平台后，把 `--token`（原 LoRA 简写语义）**重解释为画师串名**（取第一个 `--token`，add_lora 已剥掉 `:权重` 部分），`lora_map` 清空（NAI 无 LoRA 概念）；新增哨兵 `_NAI_ARTIST_NONE` 传入 `_do_draw_nai_style` 表示「明确不用画师串」，区别于空串（未指定）。
- **LLM 对话链路行为不变**：`comfyui_draw` 不传 artist 时仍沿用「平台默认画师串 → 第一个启用预设」的回落（LLM 不传就该用平台默认）。
- 帮助文案（/drawhelp 简繁两版）与指令 docstring 同步更新。

## v5.13.3（修复：NAI 余额查询 15s 就超时——前端没传等待上限、后端没接全局超时）

现象：WebUI「生图平台 → 获取余额」总是「请求超时（15s 无响应）」，而全局 `platform_gen_timeout` 根本没起作用。

根因（两端都没接全局超时，与此前修过的「生图测试 15s」同款问题、余额查询漏修）：

- **前端**：`PlatformsView.fetchQuota` 调 `apiPost("platforms/quota")` **没传 timeout**——独立模式默认 15s 就 abort，内嵌桥接模式更是 6s。后端就算还在等，前端早已放弃。
- **后端**：`webui_api` / `standalone_webui` 的 `/platforms/quota` 调 `fetch_quota(plat)` 用的是 nai_client 默认 120s，没有按「平台 timeout > 全局 platform_gen_timeout」取值。

修复：

- 前端 `fetchQuota` 比照生图测试：客户端等待上限 = max(30s, (平台 timeout 或全局 platform_gen_timeout)×1000 + 10s)。
- 两个后端 handler 计算同口径超时秒数传给 `fetch_quota`。
- `nai_client.fetch_quota` / `_fetch_quota_official` 新增 `_to_client_timeout()` 归一化：接受 ClientTimeout 或数值秒（非法回落默认），不再假设调用方传的是 ClientTimeout。

## v5.13.2（撤回体验：成功静默 + 明文「撤回」秒执行 + 防误删他人消息）

- **成功不再回「已撤回」**：撤回成功时静默收尾（图消失本身就是反馈，用户明确要求）；只有失败才回话说明原因。`/撤回` 指令与明文「撤回」共用同一流程（抽成 `_do_recall_flow`）。
- **明文「撤回」也能秒执行**：此前 @机器人 或 引用图片后直接说「撤回」（不带 `/`）会进 LLM 对话管线被当成聊天，表现为卡半天没反应。新增 `@filter.regex` 拦截器：消息恰为「撤回 / recall / 撤回图片」且【引用了消息或 @ 了机器人】时立即执行撤回流程并 `stop_event`，不再进 LLM。二者都不满足时不拦截（普通聊天里恰好整句说「撤回」照常走对话）；撤回功能未启用时也不拦截。正则刻意不含 `/` 前缀，避免与 `/撤回` 指令双重执行。
- **只允许撤回机器人自己的消息**：从 Reply 组件取 `sender_id` 校验——bot 在群里是管理员时 OneBot 的 delete_msg 能撤回成员消息，不加校验的话引用别人消息说「撤回」会误删别人的发言；现在会提示「只能撤回机器人自己发出的消息」。

## v5.13.1（优化：白名单/黑名单 ID 改为标签式列表录入）

问题：插件 WebUI 里发图白名单、绘图黑名单、撤回白名单、NSFW 群白名单都是「一个输入框」，用户不知道该怎么填（该写 QQ 号还是昵称？多个怎么隔开？）。

- `ConfigField.vue` 新增 `idlines` 编辑器：以标签（tag）形式逐条录入 QQ 号 / 群号，回车添加、点 × 删除，并显示已录入条数与操作提示；解析兼容旧数据里的逗号 / 顿号 / 分号 / 空白分隔，保存时统一按「换行」连接（与后端 `_parse_id_list` 及各处 split 逻辑完全兼容）。
- 以下 6 个字段改用该编辑器并在 hint 里补了示例（如 `123456789`）：发图白名单 users / groups、黑名单 users / groups、权限→撤回功能白名单、权限→允许发 NSFW 的群白名单。
- 采用「自定义 `editor` 标记 + 保持 `type: "text"`」的方式：AstrBot 内嵌配置页会忽略未知 `editor` 键、仍按文本域渲染（行为不变、不破坏兼容），存储格式也仍是字符串，后端无需改动。同机制此前已用于剧情模板的 `kvlines`。

## v5.13.0（修复：独立 WebUI 图库「按 QQ / 昵称筛选」不生效）

现象：独立 WebUI 图库页的「筛选用户昵称 / QQ…」输入框填了没反应，始终返回全部图片。

根因：两条 WebUI 通道只有内嵌通道接了这个参数——独立 WebUI 的 `/gallery/search`（`standalone_webui.py`）**没读取 `user` 查询参数，也没向 `image_store.search/count_search` 传 `user_filter`**，于是 `user_filter` 恒为空串、SQL 里 `AND (user_id LIKE ? OR user_name LIKE ?)` 分支被整段跳过（前端一直在正常发送 `user`，数据层也一直支持按 `user_id`(QQ) / `user_name`(昵称) 模糊查，唯独这一环断了）。

- `standalone_webui.py` 的 `/gallery/search` 补上 `user_filter = self._q(request, "user", "")`，并在 `search()` / `count_search()` 调用中传入，行为与内嵌通道（`webui_api.gallery_search`）对齐。
- 纯后端修复，前端无需改动（`user` 一早已在发送）。

## v5.12.10（新增：翻译兜底模式——主翻译无结果/失败时自动换备用翻译）

需求：主翻译为 Danbooru 时经常搜不到标签（返回空 → 片段保留中文原样进提示词），需要一个备用翻译兜底。

- 新增顶层配置 `translate_fallback_mode`（Anima 翻译分区）：可选 `off`（默认，关闭兜底）/ `danbooru` / `llm` / `api`。
- 触发条件：主翻译模式（`translator_mode` 或工作流级覆盖）**无结果**（Danbooru 搜不到、LLM 返回空）或**调用失败**（未配置、超时、网络错误）时，自动改用兜底模式再翻译一次；兜底也失败才保留原文（与既有"绝不阻断出图"一致）。
- 主备相同视为关闭（不对同一模式重试自己）；兜底产生的结果照常写入翻译缓存，同一片段下次直接命中。
- 实现重构：`_translate_segment` 拆出按模式执行的 `_translate_segment_by_mode`（danbooru 无标签现在返回空串供兜底判定），兜底逻辑在 `_translate_segment` 内统一处理，任何情况不抛异常；WebUI 的翻译测试入口（`translate_test`）传 `use_fallback=False` 保持原行为（如实报告单模式错误）。
- 新顶层键已同步进独立 WebUI 分区表「Anima 翻译」。

## v5.12.9（修复：独立 WebUI 配置页分区缺失——permissions/recall 掉进「其他」）

问题：v5.12.7 新增的「权限」「撤回」只加了 schema 顶层分组，**没同步独立 WebUI 配置页的 `GROUP_META` 分区表**——该表没覆盖的顶层键全部掉进兜底的「其他」分区。且历史上已有一批键（已读回执、`draw_auto`、`special_features`、`image_caption`、`webui_standalone`、`lora_keyword_auto` 等）长期堆在「其他」。

- 「权限」「撤回」成为与「工作流列表」「LoRA 列表」「出图行为」同级的独立分区；原「权限与图库」拆为「权限」+「图库」两个分区。
- 历史遗留键全部归位，52 个顶层键 100% 覆盖，配置页不再出现「其他」：
  - 已读回执（`draw_ack_*`）、图文消息（`image_caption`）、平台超时（`platform_gen_timeout`）、排队提示（`queue_hint_only_when_queued`）→「出图行为」；
  - `draw_auto` → 独立分区「AI 对话自动出图」；`special_features` →「特殊功能」；
  - `lora_keyword_auto` / `lora_outfit_filter` →「LoRA 列表」；`draw_ratio`、`default_comic_workflow` →「默认工作流」；
  - `enable_llm_prompt` / `enable_llm_slots` / `llm_token_stats` / `llm_rewrite_timeout` →「AI 对话与 LLM」；
  - `webui_standalone` 并入「WebUI 服务」（与分享 WebUI 同区）。
- 分区表注释加警示：新增顶层配置键必须同步 `GROUP_META`，否则掉「其他」。

## v5.12.8（修复：纯符号关键字「-」一次拉起十几个 LoRA）

现象：用户说「画 鸣潮卡提希娅，1girl, solo, …, off-shoulder kimono, …」，日志连续出现十几条 `【LoRA】 用户原话命中关键字「-」→「XX」，自动启用`——十几个不相干的 LoRA 全被挂上。

根因（两层）：

1. **库里存在纯符号关键字「-」**：不少条目的「关键字」写成 `xx - yy`（空格夹连字符），按空白拆分后产生孤立的 `-` token；
2. **`\b` 词边界挡不住符号**：`\b-\b` 在 `off-shoulder` 的连字符两侧恰好成立（`f|-`、`-|s` 都是词/非词交界），于是「-」命中了原话里的 `off-shoulder`，凡关键字里带「-」的 LoRA 全军覆没式命中。

修复（双保险）：

- `_split_lora_keywords()`：拆出的 token **不含任何文字字符（字母/数字/汉字）即丢弃**——`-`、`&&`、`——` 这类纯符号不再进入关键字列表；
- `_text_has_word()`：★不含文字字符的词一律不匹配；英文边界从 `\b` 换成环视 `(?<!\w)…(?!\w)`——对正常单词等价，但符号词永远无法卡进 `off-shoulder` 这类位置。

副作用说明：环视把 CJK 也算 `\w`，所以关键字「2」不会再从「娜娜莉2」里漏出（「莉」挡在前面），同系列消歧反而更稳。正常中英文关键字/名称匹配完全不受影响。

另：本次「鸣潮」→「清宵2」是**关键字搜索（`lora_keyword_auto`）开启下的正常行为**——「鸣潮」是「清宵2」的关键字。若不想要这类联动，关掉「LoRA 关键字搜索」即可：现在名称匹配是默认开启的，「卡提希娅」这类点名不受影响。

## v5.12.7（新增：出图消息撤回——自动定时 + /撤回 指令）

### 新功能：撤回
分两部分，各自可独立开关（配置在新增的「撤回」分组；`docs/TODO-撤回功能.md` 同步更新）：

- **自动定时撤回**：开启后，出图时直接走协议端 API 发送并捕获返回的 message_id，按「秒」延时（配置 `auto_seconds`，单位**秒**不是分钟）自动撤回机器人自己发出的图。0 = 不自动撤回；上限硬截断到 120 秒（QQ 群机器人撤回自家消息约 2 分钟窗口，超过必失败）。
- **手动 `/撤回` 指令**：用户「回复」机器人发的那张图并发送 `/撤回`（alias：`recall`、`撤回图片`）即可撤回。该指令可单独开关（`manual_enabled`，默认开）。

### 配置分组梳理（按「权限归一、配置多的独立成组」整理）
- 新增「**权限**」分组，收纳需单独授权的白名单：
  - `recall_whitelist`：撤回功能白名单（用户 ID，QQ 号）。**仅管理员与名单内用户可使用 `/撤回`；留空 = 仅管理员**，语义与平台 `allowed_users` 一致。
  - `nsfw_group_whitelist`：从顶层迁入（旧顶层键保留为隐藏项，自动迁移旧配置，避免升级丢白名单）。
- 新增「**撤回**」分组（`enabled` / `auto_seconds` / `manual_enabled`）。

### 技术约束（AstrBot 4.27/4.28 实测）
- AstrBot 平台基类**没有**撤回 API，`event.send()` 返回 `None`、拿不到自己发出消息的 message_id。故自动撤回必须自己用 `event.bot.call_action("delete_msg", message_id=...)`，而该 id 只能发送时从协议端返回值捕获——因此开启了自动撤回时，出图发送改走 `send_group_msg/send_private_msg` 并登记定时任务；未开启时保持原 `event.send` 路径，**行为零变化**。
- 当前仅 **aiocqhttp（OneBot V11）** 支持撤回自己发出的消息；其它平台自动跳过（记日志、不崩溃）。
- 自动撤回接入出图主链路、图生图、后台续画、剧情模式兜底四处发送点。

## v5.12.6（`/画` 系指令支持首 token 指定生图平台）

需求：`/画 nai 1girl` 这种写法此前无效——`nai` 不是已知工作流，于是被当成提示词的一部分，最终还是走默认引擎。

- 新增 `_is_platform_name()`：按 id / 名称匹配「已启用」的第三方生图平台（精确 → 忽略大小写 → 名称互相包含，与平台配置的查找规则一致）。
- `/画` 系指令（`/画`、`/绘图`、`/绘画`、`/生图`、`/画图`、`/作画`、`/画画`）的首 token 解析顺序改为：**先判平台，再判工作流**。命中平台（如 `nai`）就把它从提示词里摘掉、按该平台出图；其后仍可再跟一个 ComfyUI 工作流名。
- 支持的写法：`/画 nai 1girl`、`/画 nai 动漫 1girl`；`/画 真人 一个女孩`（工作流）行为不变。
- `comfyui` 不算平台名（写了也按普通词处理），避免误吞；平台不存在 / 已停用不会被识别，照旧按工作流 / 提示词处理。
- 帮助文案同步更新。

## v5.12.5（NSFW 群白名单 + 拦截不再被误判为「生成失败」）

### 新增：允许发送 NSFW 的群白名单

- 新增顶层配置 `nsfw_group_whitelist`（文本）：填群号，每行一个（也支持逗号分隔）。名单内的群不做 NSFW 拦截、照常发图；**默认留空 = 所有群都拦截**（原行为不变）。私聊始终可发，不受影响。
- 三处拦截点统一接入白名单判定：ComfyUI 出图、第三方平台（NAI 等）出图、图库取图发群。

### 修复：NSFW 拦截被当成「生成失败」，模型反复重试 / 自我纠错

- 现象：群里出图触发 NSFW 后图没发出去（`_do_draw` 不 yield），工具层按「一张都没出」处理 → 记一次后端失败 → 返回「本次生图失败」→ 模型以为失败，换 prompt / 换 seed 反复重画。
- 出图链路新增 `stats` 上报：`_do_draw` / `_do_draw_nai_style` 在 NSFW 拦截处累计 `nsfw_blocked` 计数，工具层据此区分「图已生成、只是被策略拦下」与「真失败」。
- `comfyui_draw` / `comfyui_img2img`：若本次没发出任何图但存在 NSFW 拦截，则**计为「本轮已出图」**（单轮闸门随之关门，模型再调会被拦回），并返回明确文案「图片已生成、被 NSFW 拦截、流程已正常结束，不要重试、不要改提示词重画」。
- 部分被拦（其余正常发出）时，成功返回文案附一句「另有 N 张被 NSFW 拦截未发出，这不是失败」，避免模型自行脑补去重试。

## v5.12.4（约束收尾话术：出图后不要提 LoRA / 模型 / 工作流等技术细节）

现象：模型出图后会在回复里"邀功"式复述技术细节，如「用娜娜莉 LoRA 画好啦～」——它查过、填过 `loras`，于是顺口说了出来（工具返回值本身并不含 LoRA 信息，所以只能靠说明与返回文案约束）。

- `comfyui_draw` / `comfyui_img2img` 的工具说明新增「收尾话也说人话」硬规则：只自然聊画面 / 情绪，禁止出现 LoRA / 模型 / 工作流 / 底模 / seed / 参数等词。
- 两个工具成功收尾时的返回文案同步加入该禁令（并给出反面例子），模型收尾前一定会看到。
- `caption` 配文说明新增「禁止技术细节」条目；`comfyui_comic` / `comfyui_meme_img` 的 caption 说明同步补充。
- 顺带把 `skills/comfyui-draw/SKILL.md` 里的 LoRA「别名」表述改为「关键字」（与 v5.12.1 的更名保持一致）。

## v5.12.3（LoRA 同名系列消歧：原话点名哪个就用哪个）

场景：库里同时有「娜娜莉」和「娜娜莉2」，用户说「画一张娜娜莉」——此前可能两个都挂上（「娜娜莉」是「娜娜莉2」的子串，会一起命中），或 LLM 自己填了「娜娜莉2」把版本带偏。

- **最长优先**：名称匹配阶段，若「娜娜莉」与「娜娜莉2」同时命中，丢弃短名、只保留更具体的那个。于是「画一张娜娜莉」只挂「娜娜莉」，「画一张娜娜莉2」只挂「娜娜莉2」。
- **原话优先**：LLM 显式指定的 LoRA 若与用户原话点名的名字构成「同系列」（互为包含关系，且它自己没有出现在原话里），以用户原话为准、忽略 LLM 那个——避免 LLM 误填「娜娜莉2」时把原版和 2 版一起挂上。

## v5.12.2（修复：LLM 把 loras 传成字符串，导致「娜娜莉2」被拆成「娜」「莉」「2」）

现象：日志刷出一排 `【LoRA 提示】本次请求启用「娜」/「莉」/「2」…工作流未引用且全局 LoRA 库里也找不到该名称`，且这几个都没生效（最终启用列表里其实已有「娜娜莉」）。

根因：弱模型有时把 `loras` 参数传成**裸字符串**（`"娜娜莉2"`）而不是数组 `["娜娜莉2"]`。`_parse_llm_loras()` 里 `for item in loras` 对字符串会**逐字符迭代**，于是「娜娜莉2」被解析成「娜」「莉」「2」三个 LoRA 名；补全阶段再拿这三个单字去库里找，自然找不到，只剩一排 WARN。同理 `"a,b"` 会被拆成 `a`、`b`。

修复：

- `_parse_llm_loras()`：字符串输入先包装成列表，再按 `, ， 、 ; ； 换行` 拆成多个条目——`"娜娜莉2"` 保持为完整名字，`"a,b"` 正常拆成 `a`、`b`，不再逐字符。
- `_coerce_llm_tool_value()`：数组参数收到裸字符串时包装成 `[s]`，从源头杜绝逐字符迭代。
- 名称解析后仍走原有的「去版本后缀模糊匹配」，所以 `娜娜莉2` 能命中库里的 `娜娜莉`。

## v5.12.1（重构：LoRA 搜索只认「名称 + 关键字」，且只按用户原话匹配）

定位：此前自动匹配只看「提示词关键词」，规则里还带通用词忽略表、英文长度 ≥4、单次最多补 2 条等一堆限制，且匹配对象是 **LLM 翻译后的英文提示词**——用户的 LoRA 名（尤其中文）经常匹配不上，表现为「库里明明有却没用上」。

- **搜索字段收窄**：只针对 LoRA 的「名称」与「关键字」两个字段；**描述、触发词不再参与查找**（仅用于展示与理解）。`comfyui_loras` 工具的 keyword 过滤同步收窄。
- **默认按名称匹配用户原话**：出图前用**用户原话**比对本工作流引用项与全局 LoRA 库的名称，命中即自动启用——例如用户说「画一个鉴定师」、库里有名为「鉴定师」的 LoRA，无需 LLM 显式点名即可挂上。这是新增的默认行为（此前默认完全不自动匹配）。
- **关键字搜索改为可选、默认关**：`lora_keyword_auto` 语义调整为「关键字搜索」——默认只认名称；开启后才额外用每条 LoRA 的「关键字」字段匹配。关键字配得泛时仍可能误挂，故默认关闭。
- **不再用翻译后的提示词匹配**：匹配对象固定为 `event.message_str`（用户原话），不再拿翻译/改写后的正向提示词比对——LoRA 叫什么就认什么，翻译把名字改掉不会再导致匹配失败。
- **「别名」统一改名「关键字」**：配置页字段、WebUI LoRA 卡片/详情/编辑表单、`comfyui_loras` 返回文本与各处 LLM 工具说明同步更名（工作流别名不受影响）。
- 删除不再使用的 `workflow_builder.collect_keyword_loras()` 与通用词忽略表（基于提示词的泛化匹配已整体废弃）。

## v5.12.0（优化：取图钩子不再对每条消息空跑）

- 消息前置取图钩子（`_capture_user_images_on_message` 每条消息 ALL 钩子、`_capture_user_images` on_agent_begin 钩子）原先对**每条用户消息**（含纯文本）都跑一遍图片提取，并用 `logger.info` 刷 `【取图】` 日志，刷屏且无意义。
- 新增 `_msg_has_image_comp` 组件判定：消息不含 `Image`/`CardImage`/`Reply` 组件时直接短路 return，不取图、不打日志。
- 含图片/卡片/引用的消息仍正常提取并缓存，`g_last_received`/`g_recent_user_images` 图生图兜底逻辑完全不受影响；带 `Reply` 的网络回退保留。
- 顺带把 `_extract_images` 的「开始」扫描日志从 INFO 降为 DEBUG（仅诊断用）。

注：按版本进位规则，v5.11.11 的 Z 已过 10，本版进位为 v5.12.0。

## v5.11.11（性能：缩短出图前的「前戏」——减少 LLM 往返与上下文体积）

定位：danbooru / 翻译都部署在本地、很快；前戏慢的真正元凶是**模型的多次工具往返**以及**每次推理都重发的巨大工具说明**。本轮从「工具说明体积」「查询结果体积」「串行等待」三处下手：

- **工具说明大幅瘦身（每次推理都重发，最该砍）**：所有 LLM 工具说明合计 23677 字（≈11838 tokens），每次推理都重发——画一张图 3~4 轮推理，光工具说明就吃掉近 5 万 input token，prefill 直接拖慢每轮。现把 `comfyui_draw`（12179→约 5 千字）、`comfyui_img2img`（4726→约 1.8 千字）、`comfyui_comic`、`comfyui_meme_img`（默认关闭，纯固定开销）的说明压到只保留硬规则；细则仍完整留在 `skills/comfyui-draw/SKILL.md`（按需读取），合计降到约 16 千字。
- **去掉「先读技能」指令（省一次 24KB 往返）**：`comfyui_draw` 原说明末句「先读技能再操作」会诱导模型去读 `skills/comfyui-draw/SKILL.md`（24.3 KB ≈ 12k tokens）再画——常规出图纯属白等。现明确「常规出图按本说明即可，无需读取任何技能文件；仅漫画 / NAI 法典 / 多角色等特殊情况才按需读」。
- **LoRA 查询返回精简（动态 context 炸弹）**：`comfyui_loras` 原先无过滤会把库里每个 LoRA 的「名称+别名+描述+触发词」全返回，这段会滞留在 context 里污染后续每一轮推理。现改为：带 keyword 且命中少（≤8）才展开描述 / 触发词；否则只列「名称+分类+底模」；命中超 40 条截断并提示用 keyword / category 缩小范围。
- **翻译并发 + 缓存**：`_translate_prompt` 原按逗号逐段串行翻译（N 个中文片段 = N 次串行往返）。现并发翻译（上限 4）+ 内存缓存 `(mode, 片段)`，同一片段零开销。日志打印 `含中文片段=N 个（缓存命中=x，待翻译=y）`。
- **LLM 改写/翻译提前发起、并行等待**：提前 `create_task`，与工作流 JSON 加载、参考图上传并行；上传失败取消该任务。
- **参考图并行上传**：多张参考图并发上传，总耗时≈最慢一张。
- **temp 清理 / 图库 LRU 节流**（默认 600s 一次）。
- **已读回执非阻塞**（丢后台任务）。
- **新增耗时日志**：提示词定稿处「出图前 LLM 整理耗时」、提交前「前序准备合计」。

注意：人格提示词等其它插件的 context 不在本插件控制范围；本轮只优化本插件能决定的「工具说明 / 查询返回 / 串行等待」三部分。

## v5.11.10（修复：Python 3.10 / 3.11 下整个模块无法导入）

- **修复致命语法兼容问题**：`_do_draw` 前的调试日志用了 `f"...{re.search(r'negative\\s*prompt\\s*[:：]', ...)}"` —— f-string 的表达式部分**含反斜杠**，而 Python 3.12 之前不允许（PEP 701 才放开）。这导致在 **Python 3.10 / 3.11** 上 `main.py` 直接 `SyntaxError: f-string expression part cannot include a backslash`、**插件整体无法导入**（3.12+ 才能跑，故此前未暴露）。现把正则先算到变量再进 f-string。
- 顺带修正原写法把正则反斜杠误写成两道（`\\s` / `\\b`，语义变成匹配字面反斜杠）的问题，与紧随其后的正式匹配（单反斜杠 `\s` / `\b`）保持一致。
- 已用 Python 3.10 / 3.11 / 3.12 对全项目 27 个 `.py` 文件做 `-W error::SyntaxWarning` 严格编译，全部零错误零警告。

## v5.11.9（修复：danbooru 标签链路的三个高频错误）

针对「该用 danbooru MCP 却去抓官网」「括号不转义」「拿到角色 tag 后乱补外貌」三类反复出现的问题：

- **删掉教模型「联网搜 danbooru」的错误指引**：`comfyui_draw` 说明里原有一条「第三优先：联网搜索…搜一下 XX danbooru tag」，等于在鼓励模型去抓 danbooru 源网站。现改为——**danbooru MCP 是查标签的唯一正确来源**（工具名可能是中/英文，名字含 `danbooru` / `tag` / `标签` 的 MCP 都属于它），并要求先查看自己的工具列表确认；**⛔禁止**联网搜索 / 抓取 danbooru 官网或镜像（会限流 / 403、格式易错）。只有确认工具列表里确实没有任何 danbooru MCP 时，才退而用自身知识写标签。
- **括号转义加了代码兜底**：anima 工作流提示词定稿前，对 danbooru 角色 tag 的未转义括号自动补成 CLIP 安全形式 `\(` `\)`（如 `belle (zenless zone zero)` → `belle \(zenless zone zero\)`）。采用窄匹配 + 双条件（标签名含下划线，或括号内是多词作品名），实测不会误伤 CLIP 权重写法 `(tag:1.2)`、也不会把普通英文短语 `cat (sitting)` 转义成字面括号。
- **强化「角色 tag 禁止补外观」**（`comfyui_draw` / `comfyui_img2img` 说明 + `skills/comfyui-draw/SKILL.md`）：明确列出禁项——发色/发型、瞳色、耳朵/角/尾巴/兽化特征、服装/配饰/体型；写明真实案例（角色本是**绿发**却被补 `white_hair` 直接画错），强调「有角色 tag 时你凭记忆写的外貌几乎一定是错的，拿不准就什么都不写，宁缺毋滥」；只有用户明确要求改某外观时才加那一项。
- **顺带修正 skill 与 v5.11.4 不一致处**：漫画/表情包段落原先写着「必须用 comfyui_comic、后端会自动路由」，现改为说明该功能受 `enable_comic_llm` 控制、**默认关闭**，关闭时应直接建议用户用 `/漫画`、`/表情包` 指令，不要反复重试工具。
- **清理非法转义告警**：修掉 `main.py` / `danbooru_client.py` 的 docstring 里 `\(`（非 raw 字符串中的非法转义，Python 3.12+ 会发 SyntaxWarning、未来版本将报错）——改为 `\\(`，docstring 实际内容不变。

## v5.11.8（修复：工作流名被误当平台，弹出打扰性「没找到平台」提示）

- **修复「用XX画」误报找不到平台**：LLM 有时把「用XX画」里的 XX（其实是**工作流名**）也塞进 `platform` 参数，导致 `_do_draw` 多平台分流解析不到该平台、误发「没找到可用的生图平台『XX』…这次先用默认方式画」——而工作流其实已正确命中，用户白白收到一条打扰提示。
- 修复方式两层：①代码兜底——被判为“平台”的名字若能命中已配置的**工作流精确名称或别名**，判定为工作流误填，静默按 ComfyUI + 该工作流处理（日志 `【平台】 请求名「XX」命中工作流（非平台）`），不再发提示；②`comfyui_draw` 的 `platform` 参数说明补充硬规则——名字能在 `comfyui_workflows` 列表命中时必须留空 `platform`、只填 `workflow`。
- 真正不存在的平台（名字既非工作流也非平台）仍保留原提示，行为不变。

## v5.11.7（修复：第三方平台生图缺 LLM 提示词整理）

- **补齐平台链路的提示词整理**：多平台分流后，NAI / OpenAI 兼容 / 自定义平台链路（`_do_draw_nai_style`）此前**完全不做** LLM 提示词整理——第三方插件（伴侣插件等，带 `source` 调用）传入的结构化描述（夹带 `[User image request]` 等标记、中英混杂）原样送进平台，出图崩坏。现与 ComfyUI 主链路同策略：`source` 调用时先经 LLM 整理——NAI（动漫底模）改写为 Anima/Danbooru 英文标签；其它平台清理结构标记、统一为写实中文描述；整理失败保留原提示词不阻断出图（日志 `【平台】 LLM 整理失败`）。
- 整理所用 LLM 走 `translate_llm_model` 配置（留空用 AstrBot 默认对话模型）。若该 provider 配置失效，整理会静默回退原提示词——排查时先看日志有无「LLM 整理失败」。
- 原生对话调用（无 `source`）行为不变，不做加工。

## v5.11.6（诊断：宽高决策日志）

- **新增「【宽高】决策」日志**：`_do_draw` 宽高注入前输出最终取值与来源（比例预设命中 / 用户显式传参 / 工作流默认），并附比例命中值、用户传参、工作流名与其 `default_width/height` 配置值。用于排查「指令绘图没传宽高、默认尺寸不是工作流配置的 / 宽高搞反」类问题。
- 排查结论：代码全链路（指令解析 → `_do_draw` 传参 → 宽高取值 → 按字段名注入节点 → WebUI 保存）宽高顺序均正确，无交换。此类现象的常见根因：①全局「尺寸比例预设」（draw_ratio）关键词命中，其配置值**优先于工作流默认**；②未传 `--wf` 时按风格优先级选中的默认工作流不是预期那个；③工作流配置里两个值本身填反；④两阶段工作流 + `resolution_mode=single` 只改第一个 latent，最终图取自第二 latent 原始尺寸。

## v5.11.5（体验修复：出图熔断不再补发机械收尾消息）

- **移除「（图片已经在上面发过啦，就先聊到这里吧～）」**：模型出图后若仍反复调用画图工具，单轮闸门熔断时代发的这条机械收尾语让用户观感很差（图已经发过了，再补一句纯属噪音）。现熔断改为**静默终止**（直接 `return None` 让框架结束 Agent Loop），不再代发任何消息——图早已发到聊天窗口、模型在前一次拦截（DONE_HINT）时也已自然收尾过。
- `comfyui_img2img` 闸门对齐同策略：收到硬终止信号直接熔断，不再回文本给模型（避免继续空转烧 token）。
- 出图失败路径不受影响：失败场景仍会让模型如实向用户说明情况。

## v5.11.4（约束：漫画/表情包功能改为仅指令绘制）

- 新增配置开关 `enable_comic_llm`（**默认 `false`**）：控制「漫画/表情包（带字）」功能是否允许 AI 经 LLM 工具自动绘制。
- 关闭时（`false`，当前默认）：`comfyui_comic` / `comfyui_meme_img` 两个 LLM 工具直接拒绝并提示使用指令；`comfyui_draw` 的自然语言静默漫画路由（意图命中「表情包/漫画」或点名漫画工作流）整段跳过，普通生图不再自动走带字工作流。漫画功能**仅能**通过指令绘制：`/漫画`、`/表情包`、`/表情包llm`、`/图生表情包` 等。伴侣插件走 `_do_draw` 主动生图，不经这两个工具，不受影响。
- 开启时（`true`）：恢复 v5.11.3 之前的 AI 自动配文出图能力（LLM 工具生效、静默路由生效）。
- 意图：满足「漫画功能暂时只允许通过指令去画」的诉求；后续若想让 AI 也能画，只需把 `enable_comic_llm` 设为 `true`，无需改代码。

## v5.11.3（收敛：表情包工作流仅在用户明确说「表情包」时触发）

- 收窄 `is_comic_intent` 的意图关键词：移除「气泡 / 带字 / 底部文字 / 漫画 / comic」等在正常画图描述里常见的词，避免普通生图被误路由到表情包（带字）工作流、强行注入气泡/字幕。现在只有用户明确表达要表情包（表情包 / 表情图 / 梗图 / meme / sticker）才走表情包工作流；「漫画」风格描述不再触发。用户显式点名表情包工作流、或 LLM 显式调用 comfyui_comic / comfyui_meme_img 不受影响。

## v5.11.2（修复：comfyui_draw + 漫画意图路径漏合并功能默认 LoRA/负向）

- 补全同类遗漏：用户用 `comfyui_draw` 但意图被识别为表情包/漫画时，llm_draw 内部的意图路由分支此前只注入 `slot_values` 造词、未设置 `comic_feature`，导致该路径下 `special_features` 的功能默认 LoRA/负向同样不生效。现按文生/图生补上对应功能 key（meme_text / meme_img），与 `comfyui_comic` / `comfyui_meme_img` 两条入口行为一致。

## v5.11.1（修复：功能默认 LoRA/负向在 AI 调图时不生效）

- **修复功能默认 LoRA/负向丢失**：`special_features` 里配置的 `default_lora` / `default_negative` 仅曾在「表情包指令入口」合并，而 LLM 工具路径（`comfyui_meme_text` / `comfyui_meme_img` → `llm_draw` → `_do_draw`）从未合并，导致 AI 自动调图时功能默认 LoRA/负向不生效。现统一在 `_do_draw` 内、工作流解析前合并，两条入口都生效。
- 修复 `comic.merge_feature_lora` 函数签名多写的 `self` 形参（模块级函数），此前会导致表情包指令入口在合并时报错；现与全部 3 参数调用点一致。
- 合并时机：负向仅当用户未显式给负向时补入（工作流固定负向仍可覆盖）；LoRA 仅当用户/工作流未启用同名时补入（与工作流默认叠加），用户未指定任何 LoRA（`lora_map` 为 None）也能确保功能默认 LoRA 生效。

## v5.11.0（里程碑版本：多平台生图与 LoRA 体系一轮完整重构）

自 v5.10.x 起的补丁累计较多，统一提升中间版本号。本版本涵盖的重大改动：

**NAI / 多平台生图**
- NAI 参考 API 对齐实测实现：v4/v5 模型改用 V4 结构化参数（修复负面词不生效）、2K/4K 尺寸档改为参考实测值、补全 `origin/referer/accept` 请求头、参考 Token 支持 `/user/data` 余额查询、参数钳制与采样器白名单。
- 中转站（`nai.sta1n.cn` 系）修正：`size` 只认**中文**档位键（此前误传英文键导致 2K/4K 不生效），分档阈值修正；Agnes 等严格端点不支持 `negative_prompt` 时自动去除重试；CFG 与 CFG Rescale 取值链路统一。
- NAI 画师串可点名（新增 `artist` 参数 + 预设名匹配），平台级「默认画师串 / 默认负面提示词」（均为预设下拉框）。

**LLM 调用可靠性**
- LLM 工具参数容错：别名归一（`sampler_name/workflow_id/lora_list` 等）+ 类型矫正（数字字符串/JSON 字符串）+ 未知参数丢弃告警，修复弱模型连续 TypeError 导致出图失败。
- 「用XX」消歧：仅明确指平台才填 platform，其余按 LoRA → 工作流顺序找；显式点名失败给出可见提示。
- 出图过程静默化（不再播报步骤）、异常消息脱敏（密钥/令牌/请求 id 打码）。

**LoRA 体系**
- 语义简化：默认只认**显式指定**（名称/别名）+ 工作流默认项，关键词自动匹配降为默认关闭的配置项。
- 底模硬约束：底模留空=未配置（无「通用 LoRA」），不一致/未配置拒绝注入并告警。
- 触发词：换装时剔除服饰词（黑名单可配置）+ 触发词按「核心 / 装扮」语义归位。
- 预设重做：列表化编辑器、可标记**默认预设**（默认装扮）、旧 `0|xxx` 常驻语义归位到触发词。
- 按底模写提示词（anima=danbooru 标签、z-image-turbo=中英自然语言、krea2/flux=英文自然语言），带字图片不再强制走表情包工作流。

**其它**
- 出图性能：NSFW 检测去重（原来每张图跑两遍且阻塞事件循环）、HTTP 连接复用与系统代理支持。
- 图库大图：信息栏补「工作流」字段、LoRA 显式标注「未使用」；移动端抽屉可收起（含下滑手势）、展开高度受限。

## v5.10.53（LoRA 预设重做：列表化 + 默认预设，常驻语义归位触发词）

- **语义澄清（按管理员模型重做）**：「每次都注入的词」→ 放 `trigger_words`；「装扮/造型套组」→ 放 `presets`（可多套），在其中手动标记一套为**默认预设**（默认装扮）：
  - 未点名预设时自动套用默认预设（保持 LoRA 原味造型）；
  - 检测到换装（用户说换衣服 / LLM 提示词写了新衣服）→ **跳过默认预设**，由新衣服接手；
  - 点名某套预设（`--LoRA名/预设名`）→ 用点名的那套。
- **预设列表化**：新增结构化字段 `presets_list`（{名称, 提示词, 默认}），WebUI LoRA 库把原来的 `[名|词]` textarea 换成**列表编辑器**（增删行 + 「默认预设」单选，同一 LoRA 只允许一个默认）；详情卡与卡片字段展示解析后的列表（默认/按需标记）。旧文本格式仍可识别，保存后统一升级为列表。
- **旧的 `0|xxx` 常驻预设**：语义上就是「每次都带」= 触发词。现在按触发词兜底处理并打 WARN 提示迁移，不再作为普通预设参与选择（不破坏老配置行为）。
- 换装检测抽出 `_outfit_change_hit()`，供「跳过默认预设」与「剔除服饰触发词」共用同一套判定。

## v5.10.52（默认画师串/默认负面词改为预设下拉框）

- WebUI NAI 平台配置的「默认画师串」「默认负面提示词」由手填输入框改为**预设下拉框**（可搜索）：选项即画师串预设/负面词预设列表（停用的带标注），存的是预设名。
- 后端默认负面词按预设名解析为内容（显式选中的预设即使处于停用状态也生效，属有意覆盖）；名称匹配不到预设时按原文兜底，兼容手改配置。

## v5.10.51（NAI 画师串点名 + 默认画师串/默认负面提示词）

- **LLM 可点名画师串**：`comfyui_draw` 新增 `artist` 参数（仅 nai 平台生效）。用户说「用 nai 平台加 xxx 画师串画图」时，LLM 把 xxx 填进 artist；插件先按**画师串预设名称**匹配（支持包含匹配），命中用预设内容，未命中按原文当作画师 tag。此前画师串是写死「第一个启用预设」，点名无效。
- **平台级默认画师串**：WebUI NAI 平台配置新增「默认画师串」字段（填画师串预设名）——出图未点名时自动使用，不再强制取第一个预设。
- **平台级默认负面提示词**：NAI 平台配置新增「默认负面提示词」字段，优先于全局「负面词模板」；留空回退模板行为。
- 弱模型参数容错同步：`artist_name/artist_preset/artist_string` 等别名自动归一为 `artist`。

## v5.10.50（LoRA 语义简化：默认只认显式指定，关键词自动匹配降为默认关闭的配置项）

- 听取反馈回归最简语义：**LoRA 只在两种情况下生效**——① 工作流里默认启用的；② 显式指定的（`/draw --名称`、LLM 的 `loras` 参数，按名称/别名匹配）。删除一切猜测式自动挂载。
- 提示词关键词自动匹配（含全局库兜底）降为可选配置 `lora_keyword_auto`（**默认关闭**），开启后才按关键词匹配（内部保留通用词忽略表/词边界/长度/条数上限等收紧规则）。此前该行为无条件执行，是「没让加也自动挂 LoRA」的根源。

## v5.10.49（修复 LoRA 关键词误命中：自动挂上用不上的 LoRA）

- 修复「没让加也自动挂上用不上的 LoRA」的两处误命中源，全部收紧为严格匹配：
  1. **工作流 LoRA 关键词自动匹配**（`collect_keyword_loras`）：原为纯子串匹配，LLM 翻译出的提示词满是 `1girl/masterpiece/cute` 等通用词，泛化关键词天天误命中。现改为：通用词忽略表（masterpiece/1girl/cute/score_9 等 30+ 质量词与通用 danbooru 词一律不作命中依据）+ 英文关键词 `\b` 词边界整词匹配且长度 ≥4 + 中文关键词子串且长度 ≥2。
  2. **全局库关键词兜底**（v5.10.45）：同样套用忽略表；英文别名词边界匹配（别名碎片 `to` 不再命中任何文本）、长度 ≥4；中文 ≥2；单次兜底最多补 2 条。
- 回归验证：`1girl/cute/masterpiece` 不再命中配了这些关键词的 LoRA；`猫娘/nekomimi` 等真关键词仍正常命中；别名碎片 `to`、`zankou`（对 `zankounte`）均不再误配。

## v5.10.48（提示词含服饰描述即自动剔除触发词，LLM 无需配合）

- 追加判定扩展：此前仅在「用户原话带换装意图」时剔除触发词；现新增——**最终提示词里出现服饰描述**（LLM 按用户要求把新衣服写进了 prompt，如 red hoodie / black shorts）时同样自动剔除服饰类触发词。原理：触发词是 LLM 交回后才由插件追加的，LLM 物理上无法自行剔除；prompt 里已有服饰词即说明本图要穿「触发词之外」的衣服，服饰类触发词必须让位，否则新旧混穿。LLM 只需正常把新衣服写进提示词，剔除全自动。

## v5.10.47（换装触发词过滤改为可配置项）

- 换装触发词过滤的开关、服饰词黑名单追加、换装意图词追加全部移入插件配置（AstrBot 插件配置面板新增「LoRA 触发词换装过滤」设置组），改配置保存后即时生效，不再需要提需求等版本升级：
  - `enabled`：总开关（默认开）；
  - `extra_words`：追加自定义服饰/配件词（中英文均可，逗号或换行分隔，如 armored_dress、战术背心）；
  - `extra_intents`：追加自定义换装意图语（按字面包含匹配，如 变身、换皮肤）。
- 内置 60+ 常见服饰词与常用换装句式保持默认生效。

## v5.10.46（换装时自动剔除服饰类触发词，不再依赖 LLM 筛选）

- 此前「触发词与用户要求冲突时由 LLM 传 trigger_words 筛选」完全依赖 LLM 自觉，弱模型不执行，导致「换一套衣服」时触发词里的服饰词（white kimono、thighhighs、black gloves 等）原样追加，新衣服永远画不对。
- 现改为代码层强制：检测用户原话带换装/换衣意图（换一套衣服/换成泳装/脱掉外套/穿上XX/不要和服 等句式）时，对本次追加的触发词按**服饰/配件黑名单**做 token 级剔除（英文按词边界、中文按包含），角色/发型/道具/场景词全保留。黑名单覆盖 kimono/dress/gloves/thighhighs/sweater/obi/制服/外套等 60+ 常见服饰词。LLM 显式传入的触发词列表同样过筛（再筛是无害子集）。
- 已冒烟验证：6 种换装句式全检出、非换装句式不误触；示例触发词中 7 个服饰词全剔除、5 个核心词全保留。

## v5.10.45（LoRA 启用代码层兜底：全局库关键词命中，不再纯赌 LLM）

- LLM 未传 `loras` 参数时，插件自动做**全局 LoRA 库关键词兜底**：拿用户原话（未翻译的中文名，如「来一张残虹的图」里的「残虹」）与最终提示词，对库里每条的名称/别名/关键词做包含匹配，命中即临时启用——走同一条补全链（真实文件名、底模兼容硬约束都生效）。此前 LoRA 启用完全依赖 LLM 自觉传参，弱模型一忘传就什么都不挂，触发词也随之丢失。
- 触发词机制说明：LoRA 启用后插件自动追加其全部触发词（LLM 未显式传 trigger_words 时），因此「触发词漏掉」基本是「LoRA 没启用」的下游症状，本兜底一并解决。若日志出现 `【LoRA】 LLM 显式传入筛选触发词` 但内容不全，才是 LLM 筛选错误。

## v5.10.44（底模语义纠正：留空=未配置，没有「通用 LoRA」）

- 按管理员声明纠正底模语义：底模留空=未配置/忘配，**不存在「通用 LoRA」**。注入硬约束随之收紧：工作流已标注底模时，LoRA 底模**必须存在且完全一致**——为空按「未配置」拒绝注入并提示补填；不一致拒绝注入；工作流未标注底模时无法校验，放行但打 WARN 提醒补填。
- `comfyui_loras` 结果里底模为空的条目显式标注 `[底模 未配置——不可用，需管理员补填 base_model]`，LLM 规则同步改为「底模必须完全一致、未配置的一律不用」。

## v5.10.43（「用XX」消歧重排 + LoRA 底模硬约束 + 移动端抽屉优化）

- **「用XX」消歧重排**：仅当用户明确指平台（说「平台」二字/点名平台名或类型）时才填 platform，拿不准宁可不填（错误填写会触发「找不到平台」的打扰提示）；其余「用XX」按 LoRA → 工作流顺序找。
- **LoRA 与工作流底模匹配**：工具说明新增规则——启用 LoRA 必须选「底模相同或任一方未标注」的工作流，用户指定的工作流不匹配就不要填该 LoRA 并告知，未指定时选底模匹配的工作流，没有匹配就不出图。代码层同步硬约束：全局库补全时 LoRA 底模与工作流底模均标注且不一致 → 拒绝注入并打 WARN（此前会静默强行注入）。
- **移动端大图抽屉优化**：展开高度上限 64vh→46vh（不再盖满整图）；把手加大加亮（48px/宽条/加粗标签）；新增把手**下滑手势**跟随收起（拖动超过阈值收起，吞掉合成 click 防止二次翻转）。

## v5.10.42（按底模的提示词规范 + 带字图片不再强制走表情包）

- **按底模的提示词规范**：`comfyui_workflows` 输出新增每工作流的 `[底模 xxx]` 标记；`comfyui_draw` 说明新增「提示词规范」章节——anima/illustrious 系用 danbooru 标签+质量前缀；z-image-turbo 用中/英文自然语言整句（中文尤佳）；krea2/flux/qwen 系用英文自然语言整句；pony 系才用 score_9 质量体系；并列出万能禁令（score_9 等 Pony 词只许 pony 底模）。
  原理：自然语言模型（krea2/z-image-turbo 等）不认识 danbooru「暗号」，masterpiece/score_9/text_overlay: 这类 token 会被当成「要画在图上的文字」直接渲染出来——这正是图上出现 score_9 等意外文字的原因；画面要出现的文字在自然语言系用引号写清内容即可。
- **带字图片分流收窄**：只有用户明确要求「表情包/表情/漫画/带气泡的梗图」或点名表情包工作流时才改调 comfyui_comic；普通的「图上有文字」（标题/招牌/海报字）直接用 comfyui_draw 按对应底模的文字写法画。comfyui_comic 触发条件同步收紧。

## v5.10.41（LLM 工具参数容错：别名归一 + 类型矫正，修复弱模型 TypeError）

- 日志实锤：部分 OpenAI 兼容模型（如 Agnes）不严格遵守工具 schema，编造参数名（`sampler_name`/`workflow_id`/`lora_list`）、数字传字符串、数组传 JSON 字符串，导致 `llm_draw` 连续 TypeError，出图直接失败——这也是「LoRA 一直没用上」的真正根因（调用根本没走到出图那步）。
- `_safe_llm_tool` 调用前统一做参数容错：常见别名归一（`sampler_name→sampler`、`workflow_id/workflow_name→workflow`、`lora_list/loras_list/lora→loras`、`negative→negative_prompt`、`prompt_text→prompt`、`caption_text→caption` 等）；按注解矫正类型（`"768"→768`、`"7"→7.0`、JSON 字符串→list/dict）；未知参数丢弃并打 WARN（此前直接 TypeError）。
- `_parse_llm_loras` 兼容对象数组 `[{"name":..,"weight":..}]`（此前只认 "名称:权重" 字符串，对象条目会被静默跳过）。
- 已用日志中 Agnes 的真实传参回归验证：别名归一、类型矫正、lora 对象解析全链通过。

## v5.10.40（LoRA「请求未生效」显式告警）

- 出图后比对「请求启用的 LoRA」与「实际生效列表」：有请求了但没生效的条目（如 LLM 传参与库不一致、库里缺条、model_name 为空、注入锚点缺失）时打显式 WARN 日志，说明该图不会记录此 LoRA 及排查方向。此前这种情况静默略过，只能靠对比图库记录猜测。
- 澄清记录链：LLM `loras` 参数 → active_map 叠加 → 库补全 → apply_loras 注入/改写 → `enabled` 列表入库，任一环命中都会记录；图库 LoRA 行为空（v5.10.39 起显示「未使用」）即代表该图确实未启用任何 LoRA。

## v5.10.39（大图信息栏补工作流字段，LoRA 显式标注）

- 大图查看器右侧信息栏内联补上「工作流」行（此前只在弹窗里显示）。
- LoRA 行改为显式标注：ComfyUI 记录始终显示该行——有用 LoRA 时列「名称:权重」，没用时明确显示「未使用」，不再整行隐藏，避免「没记录」和「没用」无法区分。
- 澄清：归档链路本身完整（`apply_loras` 的实际启用列表 + 工作流名都会入库），此前信息栏看不到 LoRA 行即代表那张图确实未启用任何 LoRA；是否启用也可在 AstrBot 日志里查「【LoRA】本次最终启用」一行。

## v5.10.38（LoRA 查询宽松二级匹配，修复「库里有却不启用」）

- `comfyui_loras` 查询加两级回退：严格匹配（名称/别名/描述/触发词子串 + 底模/分类过滤）失败时，① 忽略底模/分类，对名称与别名做**去版本后缀后的互相包含**近似匹配（LLM 用「安魂曲2」「Requiem v2」等带版本号的词也能查到库里的「安魂曲」，反之亦然）；② 仍为空且传了 base_model 时，忽略底模过滤列出全部（标注供 LLM 自行判断）。查不到时的返回文案同步改为引导换更短关键词/英文名/别名重查。
- `comfyui_draw` 查找链第 1 步补充：keyword 查不到要换词重查，不要一次不中就断定库里没有；★明确「不带数字/字母后缀的原版优先」规则**只用于同一角色多版本间的选择**，绝不能反过来成为「名字不带数字就不启用」的理由——修复此前 LLM 可能误读该规则而跳过无后缀 LoRA 的问题。

## v5.10.37（出图过程静默化）

- LLM 出图前经常先播报「让我先查一下 LoRA…」「正在查找平台…」等过程解说。现给 `comfyui_draw` 工具说明加「全程静默」铁律（列为三条铁律之前的第 0 条）：决定画图到图片发出之间禁止任何过程性文字，前置查询（loras/平台/工作流/danbooru/nai_codex）一律静默调用，想说的话放 caption 随图发出；`comfyui_loras` / `comfyui_platforms` / `comfyui_workflows` 三个查询工具说明同步补「静默调用」。

## v5.10.36（点名角色查找链：LoRA → danbooru → 搜索 → 不出图）

- 重写 `comfyui_draw` 的点名请求规则为严格查找链，逐步降级不许跳步：① 先查 LoRA（命中多条时优先**不带数字/字母后缀**的原版，如「安魂曲」优先于「安魂曲2」）；② LoRA 没有才查 danbooru 标签；③ danbooru 也没有才联网搜索辅助确认；④ 全都没有 → **不出图**，明确告知用户「没找到」，绝不凭记忆瞎编标签硬画。
- 与平台消歧规则划清边界：「来一张XX的图」「画个XX」这类点名角色/画风的请求不走平台匹配，只走上述查找链；「用XX平台」才按平台处理。修复此前 LLM 倾向把点名请求当工作流/平台处理、跳过 LoRA 查找的问题。
- `loras` 参数说明同步加入「同名 LoRA 原版优先」的版本选择规则。

## v5.10.35（异常消息脱敏，防敏感信息外泄）

- 新增 `_sanitize_exc_text` 统一脱敏助手：打码异常文本中的密钥/令牌（`sk-`、`STA1N-`、`Bearer`、`api_key/token/authorization/secret=`）、请求 id，压平空白并截断 200 字符。
- 套用到所有会把异常原文透传给用户/LLM 的口子：LLM 工具失败说明（`_safe_llm_tool`，此前会把含上游响应体的原始异常交回 LLM，可能被复述进群聊/TTS）、绘图配置错误、排行读取失败、平台列表查询失败、nai-codex 检索失败。
- 澄清：日志里看到的「AI执行过程中出错。错误类型: RateLimitError…」是 AstrBot 核心的 LLM 异常兜底文案（LLM 供应商 429 限流），非本插件发出；本插件出图报错只回固定可爱话术，真实异常只进日志。

## v5.10.34（「用XX」平台/工作流消歧 + Agnes 负面词兼容）

- **「用XX」消歧规则**：`comfyui_draw` 工具说明新增明确规则——用户说「用XX平台」时只按平台处理（先调 `comfyui_platforms`，命中填 platform，绝不当工作流）；只说「用XX」时先查平台列表，命中走平台，没命中再按工作流/LoRA 找；都不命中走默认并告知。此前 LLM 倾向把「用XX」解析成工作流。
- **Agnes 类严格端点负面词兼容**：部分 OpenAI 兼容端点（如 Agnes）不接受顶层 `negative_prompt` 字段，直接 400 `negative_prompt is not supported by text image queue`。现探测到该类报错时自动去除负面词字段重试一次（负面词丢弃，提示词不受影响），无需改配置。

## v5.10.33（平台显示名模糊匹配 + 平台列表查询工具）

修复「自然语言点名平台老是找不到」的三个根因：

- **新增 LLM 工具 `comfyui_platforms`**：查询已启用平台清单（名称/类型/id/默认标记/白名单标记）。此前 LLM 根本无从得知平台的显示名，只能凭对话上下文猜。`comfyui_draw` 的 `platform` 参数说明同步改为「先调 comfyui_platforms 查确切名称再填」。
- **显示名模糊匹配**：`get_platform` 匹配顺序改为 精确（id/名称）→ 忽略大小写 → 名称互相包含（仅唯一命中时生效，避免多平台歧义误伤）。LLM 传「NAI中转」也能命中「我的NAI中转」。
- **显式点名失败可见提示**：用户/LLM 明确指定了平台但未走成（不存在/已停用/不在白名单）时，出图前回一句「没找到可用的生图平台『xxx』…」并说明可用 `/绘图平台` 查看列表，不再纯静默回退 ComfyUI。

## v5.10.32（平台选择支持按类型名匹配）

- LLM 工具 `comfyui_draw` 的 `platform` 参数说明里承诺可传 `nai / openai / custom` 等类型名，但 `pick_platform` 实际只按 id/显示名精确匹配，显示名不含类型词时（如「我的NAI中转」）传 `nai` 会静默回退 ComfyUI。现补上按类型兜底：类型名命中时取该类型下第一个启用的平台；权限/停用校验逻辑不变。

## v5.10.31（修正 CFG Rescale 取值链路）

- 修复中转站「缩放引导值（cfg_rescale）」取值错误：此前误读平台配置里不存在的 `defaults.cfg` 键（兜底 7.0）再被 clamp 到 1.0，导致走中转站时永远以最大重缩放（1.0）出图，与参考直连（读 `cfg_rescale`=0.3）表现不一致。现三条链路（中转站 `cfg` 参数 / 参考 v4 / 参考 v3）统一取 `defaults.cfg_rescale`（v4/v5 默认 0.0，v3 默认 0.3，均 clamp 0~1）。
- 语义澄清：LLM 工具传入的 `cfg` 覆盖是「引导强度 scale」，不再联动污染重缩放值。
- 概念说明：scale（引导强度）决定画面多听提示词的话；cfg_rescale（CFG 重缩放，0~1）把高 CFG 的过冲（过饱和/烧图）收回来，参考默认 0，常用 0~0.3。大图详情「CFG」列显示 scale，「CFG重缩放」显示 cfg_rescale。

## v5.10.30（修正中转站尺寸键：改发中文值）

- **中转站尺寸键搞反了（关键修复）**：Nai2API 服务端源码（`sizeMap`）与 astrbot_plugin_nai_image 的修复记录均证实，中转站 `/generate` 的 `size` 参数只认**中文键**（`竖图/横图/方图/2K竖图/…/4K方图`），此前误传英文键（`2k_portrait` 等）会查表失败、回落站内默认尺寸——选 2K/4K 实际不生效且按 1 点计费。现改为发送中文键。
- 分档阈值修正：按各档实际最长边重划（1K≤1216 < 1300 ≤ 2K（1344/1600）< 1650 ≤ 4K（1728/1984））；旧 1400 阈值会把 2K 方图 1344x1344 误判成 1K。
- 关于「4K 怎么这么小」：NAI 参考单边上限 2048，物理上不存在 4096；「4K」是参考 25 点档的档位名（1344x1984 / 1984x1344 / 1728x1728），与中转站 2K/4K 档映射的像素完全一致（Nai2API README 分辨率表格），没有搞错。

## v5.10.29（WebUI 尺寸下拉文案同步）

- 补 v5.10.28 漏项：「默认尺寸」下拉框的像素文案写死在 WebUI 前端，未随 `NAI_SIZES` 同步，仍显示旧的 1536x2304 等值。现同步为参考实测档位（2K 1088x1600 / 1600x1088 / 1344x1344，4K 1344x1984 / 1984x1344 / 1728x1728）。档位 value 不变，已有平台配置无需调整。

## v5.10.28（NAI 参考 API 对齐参考实现修正）

对照参考项目 Nai2API（实测可用的 NAI 参考 API 封装）修正参考直连分支：

- **v4/v5 模型参数结构修正（关键）**：`nai-diffusion-4*/5*` 模型此前用 v3 扁平参数，负面词实际不生效。现改为参考网页端同款 V4 结构化参数（`params_version:3`、`v4_prompt`/`v4_negative_prompt` caption 结构、`uncond_scale:0.00001`、`prefer_brownian:true` 等）；v3 及以下模型保持原扁平参数。
- **画师串换行拼接**：参考分支 artist 与提示词改用换行分隔（对齐参考网页端），不再用逗号硬拼。
- **尺寸档位修正**：2K/4K 档改为参考 API 实测可用值（2K 1088x1600 / 1344x1344 / 1600x1088；4K 1344x1984 / 1984x1344 / 1728x1728）；此前 1536x2304、2048x3072 等超出参考单边 2048 与像素配额限制。中转站尺寸键分档阈值同步修正（4K 档不再误判为 2K）。
- **参数钳制**：宽高钳到 128~2048、steps 钳到 1~50、引导系数 1~20、cfg_rescale 0~1；v4/v5 采样器走参考白名单，非法值回落 `k_euler_ancestral`（此前可能上游 400）。
- **请求头补齐**：参考请求加 `origin/referer/accept`（对齐参考网页端，降低被拒风险）。
- **参考 Token 余额查询**：NAI 参考平台（非中转站）「获取余额」现支持 `GET /user/data` 解析订阅固定/购买点数之和，此前仅中转站可查。

## v5.10.27（出图链路性能审计优化）

- NSFW 检测去重：此前每张图跑两遍 onnx 推理（归档内部同步跑一遍——直接阻塞事件循环、卡住整个 bot；群聊发送前再跑一遍）。现改为发送前只跑一次（线程池），结果同时供归档打标与群聊拦截复用；ComfyUI 与第三方平台两条链路统一处理。
- HTTP 连接复用：`nai_client` 此前每次请求（含每次重试）都新建 `ClientSession`，无连接复用，高延迟网络下每张图多花 1~3 秒在 TCP+TLS 握手。现改为进程级共享会话（连接池 keep-alive + DNS 缓存）。
- 支持系统代理：aiohttp 默认 `trust_env=False` 会忽略 `HTTP(S)_PROXY` 等环境变量，走代理部署时会直连超时再退避重试（2/4/8s），表现为「莫名慢」；现共享会话 `trust_env=True`。
- 会话平台覆盖读取加 mtime 缓存，出图链路不再每次同步读盘。
- 性能无变化项（有意设计，保留）：瞬时错误退避重试 2/4/8s；NAI 中转站 `nocache=1` 强制重新生成。

## v5.10.26（回退出图内联平台标签）

- 撤销 v5.10.23 在每张出图回执末尾追加「🖼 平台：xxx（本会话）」标签的行为（出图带尾巴观感不佳）。当前会话所用平台改为在 `/绘图平台`（或 `/平台`）指令里查看：发该指令（不带参数）即返回「当前生图平台：NAI（本会话覆盖）」及可用平台列表。

## v5.10.25（图库大图移动端优化为底部抽屉）

- 移动端大图查看器改为「图片全屏铺满 + 底部毛玻璃抽屉」布局（参考分享页大图）：信息面板浮在图片下方、半透明模糊、可滚动，顶部加拖拽提示条；操作按钮加大点击区域；左右切换箭头改为浮在图片两侧；图生图移动端纵向堆叠；图片区 `touch-action: none` 避免横向滑动被当成返回手势。

## v5.10.24（修复刷新数据按钮死循环报错）

- 修复顶栏「刷新数据」按钮点击后控制台报 `Maximum call stack size exceeded` 的问题：`refreshAll` 派发 `anima:refresh` 事件后，App 又监听该事件回调 `refreshAll` 自身，形成无限递归。移除该自引用监听，刷新按钮只负责派发事件、由各视图的 `useRefresh` 订阅处理。

## v5.10.23（出图回执标注当前生图平台）

- 出图时在配文/报告末尾追加当前会话所用平台的标签（如「🖼 平台：NAI（本会话）」），无论通过 `/draw`、自然语言还是图生图触发都会显示；默认 ComfyUI 不标注（不打扰）。这样无需再单独发 `/绘图平台` 即可知道本会话用的是哪个平台。
- 备注：`/绘图平台`（或 `/平台`）不带参数即可查询当前平台与可用平台列表、切换本会话平台（`/绘图平台 重置` 恢复默认）。

## v5.10.22（大图详情生成信息内嵌可滚动展示）

- 大图查看器右侧信息面板将生成信息（触发词 / 正向提示词 / 负面提示词）直接内嵌为固定高度（上限 280px）、可滚动的区域，不再只藏在弹窗里；右侧面板本身也改为纵向可滚动，避免内容被裁切。
- 保留「弹窗查看完整生成详情」按钮（额外包含工作流），用于需要一眼看全的场景。

## v5.10.21（余额展示改徽章样式）

- NAI 平台余额由普通文字改为醒目的胶囊徽章：绿色高亮、大号粗体数字 + 轻微发光，token 停用（`enabled=false`）时转为橙色警示；失败/未获取提示保持原有样式。

## v5.10.20（NAI 默认尺寸补充 2K / 4K 方图）

- NAI 平台「默认尺寸」下拉补齐「2K 方图 2048x2048」与「4K 方图 3072x3072」。后端 NAI_SIZES 与中转站尺寸键（2k_square / 4k_square）本就支持，仅前端下拉漏列，现已补全；方图档点数同样随模型版本显示（2K=15、4K=25）。

## v5.10.19（独立 WebUI 补齐 /platforms/quota 路由）

- v5.10.18 修复了余额查询接口本身，但独立 WebUI（18848 端口）的 `_dispatch` 未注册 `/platforms/quota`，导致「获取余额」在独立页报 404。本版补齐该路由，独立页与内嵌页均可正常查余额。

## v5.10.18（修复 NAI 中转站余额查询接口）

- 余额查询接口由错误的 `POST /api/api/getUser` 改为正确的 `GET /api/me?token=<api_key>`（sta1n 中转站），直接返回 `balance` 字段即剩余点数。
- 前端余额展示精简为「余额 N 点」，并随 `enabled=false` 提示 token 已停用。

## v5.10.17（NAI 平台配置：模型下拉 + 尺寸点数展示）

- NAI 平台「模型」改为下拉选择（V4.5 / V5 完整版与精选版，可自由输入其它模型名）。
- 「默认尺寸」下拉按 sta1n 中转站点数在尺寸后追加展示（括号）：V4.5 基础档 1 点、V5 基础档 5 点，2K=15 点、4K=25 点；点数随所选模型版本实时联动，且仅在「走中转站」开启时显示。
- 对齐 astrbot_plugin_nai_image 的模型/尺寸点数说明（V4.5 基础 1 点、V5 基础 5 点，2K/4K 同 15/25）。

## v5.10.16（修复 NAI 中转站出图尺寸与平台默认配置不符）

- 根因：NAI 中转站（nai.sta1n.cn）只认英文尺寸键（portrait/landscape/square/2k_portrait/2k_landscape/2k_square/4k_portrait/4k_landscape/4k_square），旧版 `_nai_relay_size` 输出的是中文键（竖图/横图/方图…），中继站不识别会回落默认尺寸，导致「未指定尺寸时出的图」与平台「默认尺寸」对不上（对齐 astrbot_plugin_nai_image 的 IMAGE_SIZES）。
- 修复：`_nai_relay_size` 改为输出中继站识别的英文尺寸键（方向由长宽比定、档位由最长边定：<1400=1K，1400~<2500=2K，>=2500=4K）。NAI 参考直连仍按像素宽高直传，不受影响。

## v5.10.15（生图平台列表新增 NAI 余额查询）

- 生图平台列表（WebUI 生图平台页）新增 NAI 余额展示：进入/点「刷新」时自动拉取所有 NAI 平台的剩余额度（对齐 astrbot_plugin_nai_image 的 `/api/api/getUser` 查询），每个 NAI 平台卡片显示「剩余额度 / 余额」，token 被停用时标黄警告。
- 每个 NAI 平台卡片新增「获取余额」按钮，可手动单独刷新。
- 后端：新增 `nai_client.fetch_quota(plat)` 与 WebUI 路由 `POST /platforms/quota`（仅 nai 类型，入参为平台条目 dict，取 base_url / api_key）；失败返回 `{ok:false, message}`。

## v5.10.14（修复新生成图被默认标为收藏 ★ 的 bug）

- 根因：`image_store.archive_image` 的 INSERT 语句 VALUES 列表存在列/值错位——字面量 `1,0` 落在了 `source` / `use_count` 列位，导致整行后移两位：① `source` 被硬编码成 `1`（所有归档图的来源列都错）；② `starred` 列被喂入了 `source` 字符串（`"gen"` / `"nai"` 等），SQLite 以文本存入，`bool("gen")` 为真，于是**每张新生成的图都显示为已收藏**。
- 修复：`source` 改用占位符取真实来源值，`starred` / `use_count` 显式默认 `0`。新图不再默认收藏。
- 受影响的历史数据（v5.10.13 及更早）：旧归档行的 `starred` 存的是来源字符串、`source` 存的是 `1`。如需清理，可对 `starred` 为文本值的行执行 `UPDATE images SET starred=0 WHERE typeof(starred)='text'`（只重置错误行、保留真正手动收藏的整型 1），并酌情把 `source=1` 的旧行校正为实际来源；此步为可选数据修复，不影响新图。

## v5.10.13（接入「所长 NovelAI 法典」提示词词库：新增 nai_codex 检索工具）

- 新增 LLM 工具 `nai_codex`：封装 `skills/nai-codex/search.py`，检索「所长 NovelAI 法典」全量 tag 词库（常规 5111 条 + 色色 9471 条），返回匹配的 NAI tag 串（含 artist: 画师串、权重记号 `[[]]` `{{}}` `::` 等），供 LLM 原样拼进 NAI 生图提示词。参数：`keyword`（必填）、`scope`（默认 sfw，可选 sfw/nsfw-a/nsfw-b/all）、`full`（是否返回完整 tag 串）、`limit`（条数上限）。
- `comfyui_draw` 工具描述新增指引：走 NAI 且要「特定画风 / 画师串 / 角色 / 服装 / 体位 / 异种 / 捆绑」等精确效果时，先调 `nai_codex` 拿到现成 tag 串再拼 prompt，避免 LLM 凭记忆乱拼 NAI 标签；普通泛化画面可不查。`scope` 默认 sfw，仅用户明确要涩涩内容才传 `nsfw-a`/`nsfw-b`。
- 随插件分发用户提供的 `skills/nai-codex/` 技能（SKILL.md + search.py + data/ 三册 TSV 词库），并为其 `search.py` 增加可被插件 import 调用的 `search()` / `format_results()`（CLI 行为不变）。
- 技能 `skills/nai-params/SKILL.md` 新增「配合 nai-codex 法典拼 NAI tag」小节，说明用 `nai_codex` 工具注入精确画风/画师串；`skills/nai-codex/SKILL.md` 注明在插件内应直接调用 `nai_codex` 工具而非自跑 Python。

## v5.10.12（平台切换指令加「绘图」前缀 + LLM 可自主定 NAI 生图参数）

### 1. 生图平台切换指令加「绘图」前缀
- 主命令名由 `/平台` 改为 `/绘图平台`（如 `/绘图平台 NAI` 切换本会话平台），更直观、与绘图系指令统一。旧名 `/平台`、`/生图平台`、`platform`、`platforms`、`切换平台` 全部保留为别名，历史用法不受影响。
- 同步更新指令内部命令词剥离列表、状态提示文案、帮助与用法提示，均为 `/绘图平台`。
- README 指令表新增 `/绘图平台` 一行说明。

### 2. LLM 生图时可自主决定 NAI / OpenAI 平台参数并透传
- `comfyui_draw` 工具新增 4 个可选参数：`cfg`（引导系数 / NAI 的 scale）、`steps`（步数）、`sampler`（采样器）、`noise_schedule`（噪声调度），仅对 nai / openai 类第三方平台生效，ComfyUI 忽略；不传=回落平台配置默认值。参数从 `comfyui_draw → _do_draw → _do_draw_nai_style → nai_client.generate → _gen_nai/_gen_openai` 全链路透传，真正覆盖平台固参参与生图。
- NAI 出图归档时记录**实际生效**的 cfg/steps/sampler（覆盖优先、否则平台默认），大图详情的「CFG/步数/采样器」行能正确显示本次真实值。
- 负向提示词保持自动套用「已启用的负向模板」（不传 negative_prompt 时由 `enabled_negative_text()` 合并），无需 LLM 手拼。
- 新增技能 `skills/nai-params/SKILL.md`：说明 NAI 各参数含义、取值区间、对画风/速度的影响，以及何时该传/不该传，引导 LLM 在走 NAI 平台时自主、合理地决定参数；`comfyui_draw` 工具描述已指向该技能。

## v5.10.11（图库大图详情显示 NAI 等平台参数）

- 修复大图详情不显示 NAI/第三方平台生图参数：此前平台生图入库（`main.py` 平台归档分支）调用 `archive_image` 时没传 `cfg`/`steps`，这两个列默认 NULL，前端 `item.cfg != null`/`item.steps != null` 不成立，故「CFG/步数」行不显示。现从平台 `defaults` 取 `cfg`（NAI 引导系数参考叫 scale，兜底取 `scale`）与 `steps` 写入。
- 大图详情新增展示 `extra` 里的平台专有参数：采样器、噪声调度、CFG重缩放（`scale` 不重复显示，因已并入顶部 CFG 列）。ComfyUI 链路本就存了 cfg/steps，不受本次改动影响。

## v5.10.10（修复图库回收站全局序号 WARN）

- 修复 `[图库] 计算全局序号失败: Incorrect number of bindings supplied. The current statement uses 3, and there are 4 supplied.` 告警。`image_store._gidx_rank` 在 `trash=True` 时把 `where` 设为字面量 `deleted=1` 却给 `args` 多塞了一个无对应占位符的 `1`，导致回收站路径（尤其无 owner 时）SQL 绑定参数数量不匹配、该 warn 刷屏，且回收站条目 gidx 编号回退为 1。改为 `args = []`（deleted 是字面量，无需参数）。

## v5.10.9（图库回收站卡片支持恢复/彻底删除）

- 修复图库卡片在「回收站」视图下无法删除的问题：此前回收站视图的卡片操作和普通视图完全一致（只有收藏 + 删除(移入回收站)），没有彻底删除入口；点卡片上的🗑只是把已在回收站的图「再移一次回收站」（`image_store.delete` 对 deleted=1 直接返回 True，无可见效果），看起来像是「删不掉」。彻底删除之前只能从大图查看器里点，卡片上找不到。
- 现回收站视图卡片右上角改为显示「↩ 恢复」与「🗑 彻底删除」两个按钮：恢复调用 `/gallery/restore`，彻底删除带二次确认（popconfirm）后调用 `/gallery/purge`（删除文件+记录+标签，不可恢复）。普通视图卡片仍保持收藏+删除(移入回收站)。后端 `delete`/`restore`/`purge` 逻辑本身无问题。

## v5.10.8（图库星标视觉歧义修复 + star 接口静默收藏加固）

- 修复图库卡片「看起来自动收藏了」的视觉歧义：图库网格每张卡右上角的星标按钮此前始终显示实心★，未收藏与已收藏仅靠「白★ / 金★」区分，用户极易把常显的星按钮误读成「这张图被自动收藏了」。现改为**未收藏显示空心灰☆、已收藏才显示实心金★**，一眼可辨。数据库层面生成本就不收藏（`archive_image` 写入 `starred=0`），「仅收藏」过滤按 `starred=1` 也查不到生成图，佐证此前是视觉误读而非真的自动收藏。
- 加固 `/gallery/star` 接口（`webui_api.py` 内嵌页 + `standalone_webui.py` 独立 WebUI 两条通道）：`on` 参数默认由「收藏(True)」改为「不收藏(False)」，任何不带 `on` 字段的请求不再静默标星（正常前端 `onStar` 始终显式带 `on`，无回归）。

## v5.10.7（修复 NAI 中转站请求格式）

- 修复 NAI 中转站（`via_middle_station=true`）生图请求：之前错误地用 `Authorization: Bearer` 头 + `prompt`/`width`/`height` 字段，与 `nai.sta1n.cn` 等中继站接口对不上，导致中继站回「密钥无效或已被禁用」且被当作图片原样发回。
- 对齐参考插件 `astrbot_plugin_nai_image`：鉴权改为 `token=` 查询参数；提示词用 `tag=`、负向用 `negative=`；尺寸用**中文尺寸键**（竖图/横图/方图/2K竖图…，由像素宽高自动映射，中继站不认像素宽高）；补齐 `model`/`artist`/`steps`/`scale`/`cfg`/`sampler`/`noise_schedule`/`nocache` 字段。
- 中转站失败时返回 SVG 错误页，现自动识别并报错（不再把 SVG 当成品图发给用户）。
- 注意：若修复后仍提示「密钥无效或已被禁用」，说明填的 token 本身被中继站拒绝——中转站用的是**中继站自己的 token**（在 nai.sta1n.cn 注册获取），不是你 NovelAI 账号的 API Key。

## v5.10.6（生图平台：会话级切换 + 白名单）

- 新增 `/平台` 聊天指令，支持**会话级**生图平台切换（多个第三方平台同时启用时，指定本会话用哪个）：
  - `/平台` 或 `/平台 状态`：查看当前平台（本会话覆盖 / 全局默认）与可用平台（★=你可用、⛔=无权限）。
  - `/平台 <名称或id>`（如 `/平台 NAI`）：切换本会话生图平台，之后该会话绘图默认走它。
  - `/平台 切换 <名称>` / `/平台 重置`：同上切换 / 恢复全局默认。
  - `/平台 全局 <名称>`：仅管理员，设置全局默认平台（等价于 WebUI 改 active）。
- 白名单：切换受平台 `allowed_users` 限制——空=仅管理员可切；非空=管理员+名单内用户。无权限用户切换会被拒；非白名单用户即使在本会话也只会在各自绘图时按权限回退 ComfyUI（不会蹭到别人的平台）。
- 实现：`PlatformStore` 新增会话覆盖存储（独立文件 `platform_session_override.json`，不被 WebUI 整包保存清空），`pick_platform` 在未显式指定平台时优先用本会话覆盖再回落全局 `active`；绘图解析（`main.py` 多平台分流）带入 `session_id`，自动覆盖 `/绘图`、正则触发、图生图、漫画及 `comfyui_draw` LLM 工具全部出图路径。

## v5.10.5（图库大图：显示平台名称 + 生成详情弹窗）

- 平台名称：归档时新增 `platform_name` 列（旧库自动 ALTER 补列），存平台配置里的「名称」（如「我的NAI」），第三方生图与平台测试都写入；大图详情「平台」行改为「名称 · 类型 / 模型」（如「我的NAI · openai / xxx」），仅有类型时回退原「openai / 模型名」。
- 生成详情弹窗：大图信息面板的 工作流 / 触发消息 / 正向提示词 / 负面词 行移出（之前直接铺在侧栏导致拥挤），改为一个「📋 查看生成详情」按钮，点击弹出独立浮层展示这四项（长文本可滚动、不撑爆侧栏）。
- 层级修复：详情浮层用独立 `<teleport to="body">` 且 `z-index:10001`，高于大图查看器的 `9999`，不会被大图遮住（此前「再加弹窗被大图挡住」即此层叠问题）；大图关闭时自动收起详情浮层，Esc 优先关详情浮层、再关大图。

## v5.10.4（修复：平台测试/第三方生图被前端 15s 硬截断 + 平台可配超时）

- 根因：平台连通性测试走独立 WebUI 时，前端 `standaloneRequest` 默认客户端超时 15000ms（15s），后端即使用更长超时也没用——前端 15s 就 abort，报「请求超时（15s 无响应）」。慢平台（NAI / MiniMax / OpenAI 兼容 / 自定义）出图常 >15s，必失败。
- 修复：平台测试请求的客户端等待上限改为「平台专属 timeout > 全局 platform_gen_timeout（默认 180s）」再 +10s 缓冲，最低 30s，彻底覆盖前端 15s 截断；内嵌页默认 6s 也一并被覆盖。
- 新增全局配置 `platform_gen_timeout`（秒，默认 180）：第三方生图平台单次生图请求的 HTTP 总超时；平台自身可在「平台配置」里单独设 `timeout` 覆盖此项。
- 后端 `nai_client.generate` 新增 `timeout` 透传：平台测试、/绘图 走第三方平台、均按该值设置 aiohttp `ClientTimeout`（total=timeout, connect=min(60, timeout)）；缺省回落原 `_DEFAULT_TIMEOUT`（total=120, connect=60）。
- 平台编辑表单新增「请求超时(秒)」输入：0 或留空 = 用全局默认；否则覆盖为本平台专属超时（客户端与后端都按此值等待）。
- 平台测试回执新增 `timeout` 字段，便于确认实际生效的超时值。

## v5.10.3（平台生图连接超时延长 + 图库按平台筛选 / 大图详情显示平台）

- 超时：平台生图连接超时（aiohttp connect）由 15s 提至 60s，慢服务器 / 弱网络不再「15s 就不等了」直接报连接超时；ComfyUI 服务器探测整体超时 15s→60s、握手探测 8s→20s（仅影响「/绘图服务器状态」不可达探测的返回速度，不阻塞正常出图）。
- 图库平台筛选：images 表本就有 platform 列（`search` / `count_search` 新增 `platform` 过滤，两端 WebUI 的 `gallery/search` 透传）；stats 新增 `platforms` 分布（平台名 + 命中数）。
- 前端图库页新增「平台」下拉筛选，选项由 `gallery/stats` 的 `platforms` 动态生成（只列出图库里真实存在且有图的平台）。
- 大图详情：原「平台」行仅在非 comfyui 时显示，改为始终显示（含默认 comfyui），并附带 model（如 NAI 模型名），点击任意图即可看到出自哪个平台。

## v5.10.2（紧急修复：图库 archive_image 写库 SQL 占位符错位，导致所有出图/平台测试均「图片未入库」）

- 根因：v5.8.0 给 images 表加 platform/model/negative/extra 4 列时，archive_image 的 INSERT 列列表（36 列）与 VALUES 占位符（仅 35 个）未对齐，sqlite 报「列数/值数不匹配」→ 每次归档（含 ComfyUI 出图与第三方平台）都写库失败、返回 None，前端显示「图库未启用，图片未入库」（文案误导：实际图库已初始化，只是写库失败）。
- 修正 INSERT 占位符：36 列 = 34 个 `?` + 2 个常量（use_count=1、starred=0），与参数元组（34 项）严格对齐；已用真实 schema（CREATE 字面列 + ALTER 补列共 40 列）逐条复验全部 INSERT/UPDATE 无缺失列。
- 平台连通性测试回执文案纠错：区分「图库未启用或初始化失败」(gallery 为 None) 与「图片入库失败（详见后端日志）」(gallery 在但写库异常)，新增 `gallery_disabled` 字段由前端分别展示，不再统一误报「图库未启用」。

## v5.10.1（修复：下载带签名的临时图片链接 403 SignatureDoesNotMatch）

- 部分平台（如 SenseNova）返回的图片 URL 含已编码的签名参数（X-Amz-Credential 里的 %2F），aiohttp 按未编码处理会二次编码成 %252F，签名失效 → 403 SignatureDoesNotMatch（生图成功、下载失败）。
- 请求统一改用 yarl.URL(..., encoded=True)，保持 URL 原样不被二次编码。

## v5.10.0（修复「图已生成但测试失败：Connection closed」+ 请求详情弹窗重做）

- 重要修复：请求器此前在 aiohttp 会话内返回响应对象，调用方在会话关闭后才 read()，大响应体（返回 URL 后下载图片）抛 "Connection closed"，表现为「图其实已经生成、详情里有 URL，却报测试失败」。现改为在会话关闭前读完响应体，返回 (status, headers, body_bytes)，全部平台受益。
- 请求详情弹窗重做：每次尝试一张卡片（标题+状态徽标），URL 区独立高亮可复制，请求头/Query/请求体/响应改为折叠分区，JSON 自动格式化，错误红色高亮；全面修复文字溢出（自动换行 + 可横向滚动）。

## v5.9.9（紧急修复：openai 端点归一后拼接重复 /v1，全部地址 404）

- v5.9.4 归一逻辑把 base 补成 /v1 结尾，但实际请求拼接仍用旧代码 base + /v1/images/generations → 双重 /v1（apihub.agnes-ai.com/v1/v1/...），所有填法 404。
- 修复拼接为 base + /images/generations，并已用与插件同款逻辑的真实验证覆盖 10 种填法全部通过（裸域名/带 /v1/误填完整端点/带 /api 前缀）。

## v5.9.8（重要修复：热更新依赖重载列表缺失新增模块，导致「前端新版、生图链路旧版」）

- main.py 热更新时只强制重载 webui_api/standalone_webui 两个模块；v5.8.0 新增的 platform_store/nai_client 不在列表中——从 v5.8.x 热更上来的实例，sys.modules 里一直是旧版生图链路代码（无地址归一等修复），表现为「版本号是新的、预设是全的，但请求行为像旧版」（如 /v1/v1 双重拼接）。
- 热重载列表扩展为全部自研模块（webui_api/standalone_webui/platform_store/nai_client/comfyui_client/workflow_builder/comic/danbooru_client/image_store/story_store/quota_store/oplog_store/token_store/nsfw_detector/translate_client），今后新增模块不再遗漏。
- ★建议装完本版本后完整重启一次 AstrBot（清除本次已被污染的模块缓存）。

## v5.9.7（修复：openai 平台尺寸未按用户填写值发送）

- openai 类型此前把尺寸强制转成 宽x高 像素格式（非标准值解析失败时回落默认），导致「额外参数」之外填的尺寸（如 2K、1536x1024）未生效。现改为 size 字段原样透传：精确像素与 2K 等档位写法均按填写值发送，由上游自行标准化。

## v5.9.6（请求详情弹窗结构化美化）

- 详情弹窗从原始 JSON 改为结构化卡片：每次尝试一张卡（方法+状态徽标按 2xx/4xx/错误着色）、URL 一键复制、请求头/请求体/响应分区展示、JSON 自动格式化缩进，响应错误红色高亮。

## v5.9.5（请求详情改为独立弹窗，测试失败也可查看完整请求流程）

- 「查看请求详情」改为独立弹窗展示完整请求流程：每次尝试（含重试）的 method/URL/请求头（脱敏）/请求体、HTTP 状态与响应原文。
- 测试失败（HTTP 400/401/超时/连接错误等）同样记录并可查看详情——之前只有成功后才能看。

## v5.9.4（接口地址自动归一 + 测试「查看请求详情」）

- openai 平台接口地址智能归一：填裸域名（api.openai.com）、带 /v1、甚至误填完整端点（.../v1/images/generations）都能正确拼出最终请求，不再因多写一段而 404/400。
- 平台测试新增「查看请求详情」：展开可见实际发出的 method/URL/请求头（Authorization 脱敏）/请求体/HTTP 状态/响应原文（截断 2000 字符），一眼定位 Key 错、地址错、参数错。

## v5.9.3（修复：OpenAI 兼容平台默认发送 parameters 对象被严格端点 400 拒绝）

- v5.8.x 起 openai 类型默认把 negative/seed 等打包进 parameters 对象（NAI 中转私有扩展），标准 OpenAI 兼容端点（Agnes/SenseNova/newapi 等）对未知字段直接 400：parameters is not supported by text image queue。
- 修复：默认不再发送 parameters，负面词放顶层（不支持的上游忽略）；新增「parameters 包装」开关（默认关），仅 NAI 中转等私有扩展端点开启。
- 额外参数条目随开关并入顶层或 parameters。

## v5.9.2（新增 SenseNova 日日新 U1 Fast 快速预设）

- U1 Fast 走 OpenAI images 兼容端点（token.sensenova.cn/v1/images/generations），openai 类型直接可用，预设已内置 watermark=false（公测免费去水印，按参考插件建议显式传入）。
- 尺寸为 11 种固定档位（2K 分辨率），默认 2048x2048（1:1）；出图尺寸建议用档位值。
- 图片 URL 为临时链接（1 小时失效）——本插件出图后立即下载归档，本地永久保存，不受影响。

## v5.9.1（新增 Agnes Image 快速预设：2.0/2.1/2.5-flash，当前全部免费）

- Agnes 的生图 API 是标准 OpenAI images 兼容（apihub.agnes-ai.com/v1/images/generations，Bearer 认证，data[0].url / b64_json 响应），openai 类型零适配直接可用。
- 快速预设新增「Agnes Image」：默认模型 agnes-image-2.5-flash（可改 2.0/2.1），精确尺寸写法会被上游自动标准化；需 2K/4K 或特定比例时用「额外参数」条目加 size=2K、ratio=16:9。
- SenseNova 日日新：参考文档站为 JS 动态渲染无法抓取 U1 Fast 章节，等拿到该节文档内容/抓包后适配（其兼容地址也可先手动用 openai 类型试）。

## v5.9.0（新增 MiniMax 协议适配：海螺 image-01 / image-01-live）

- 新增 minimax 平台类型：同步 JSON 协议（POST /v1/image_generation），端点自动归一（填根域名/带 /v1/带端点路径均可），支持 image-01（宽高像素）与 image-01-live（宽高比自动映射最接近档位）、negative_prompt、额外参数并入请求体、自定义请求头，响应兼容 image_base64 与 image_urls 两种格式，base_resp 错误码透出。
- 快速预设「MiniMax」改为真适配（不再走 custom 条目示例）。
- 说明：SenseNova 日日新暂未接入（参考插件中未挖到完整请求构造，需参考协议文档确认端点与签名方式后适配）；OpenRouter 文生图无需适配——快速预设选「newapi / one-api 中转」，地址填 https://openrouter.ai/api 即可。

## v5.8.9（预设扩充至 12 个：Together/智谱 CogView/xAI/MiniMax/Pollinations；custom 支持 GET 直链）

- 新增预设：Together AI（FLUX 系）、智谱 CogView（cogview-3-flash 免费）、xAI（grok-2-image）、MiniMax image-01（条目式 custom 示例）、Pollinations（免费直链，无需 Key）。
- custom 平台支持 GET 直链类服务：GET 且无请求体参数时不携带 body；占位符新增 prompt_encoded（URL 编码后的提示词，用于拼 GET URL）。
- custom 类型放宽 API Key 校验（如 Pollinations 无需 Key）。

## v5.8.8（添加平台快速预设：NAI 参考/中转站、OpenAI、newapi、硅基流动、豆包一键预填）

- 添加平台弹窗新增「快速预设」：选常见平台模板即自动预填类型/地址/模型/默认参数，只需填 API Key（参考伴侣插件多平台枚举思路，保留条目式自定义能力）。
- 预设含：NAI 参考、NAI 中转站、OpenAI 参考、newapi/one-api 中转、硅基流动、豆包（火山方舟）、空白自定义。
- 预设可后续继续扩充（Gemini/OpenRouter 等非 OpenAI 兼容协议协议适配在二期规划）。

## v5.8.7（平台配置自动落盘，修复刷新丢失）

- 修复：新增/编辑平台、预设后只进了页面列表，还需手动点顶部「保存」才会写盘——漏点即刷新丢失。现在「确定」/删除/启用切换均自动保存，失败有明确报错提示。

## v5.8.6（平台连通性测试：真实生图一张 + 图片预览 + 自动入库）

- 平台编辑弹窗新增「连通性测试」：不必先保存，直接用表单当前配置真实调用生图一张（会实际消耗平台额度），失败时显示上游具体错误。
- 成功后弹窗内直接显示图片预览、耗时、尺寸、Seed；图片自动归档入库（打「平台测试」标签，图库可查）。
- 接口 POST /platforms/test（内嵌页与独立 WebUI 双侧），测试提示词可自定义。

## v5.8.5（平台自定义请求头与额外参数条目化，参考伴侣插件生图配置）

- 所有平台新增「自定义请求头」条目编辑（逐条 Key/Value，值支持 api_key 等占位符），用于鉴权、地区路由等；兼容 v5.8.0 的 dict 存储。
- OpenAI 兼容 / 自定义 HTTP 平台新增「额外参数」条目编辑（逐条 参数名/值/类型：文本、数字、布尔、JSON）：OpenAI 平台并入请求体顶层（中转站与模型专属字段，如 response_format、style）；自定义 HTTP 平台逐条拼装请求体（value 支持 prompt/negative/width/height/seed 占位符），彻底告别手写 JSON。
- 自定义 HTTP 的 JSON 模板降级为高级兼容选项（填写后优先于条目）。
- NAI 参考接口参数严格校验，不开放额外参数（仅自定义请求头）。

## v5.8.4（PC 侧边栏补「生图平台」菜单项）

- PC 侧边栏（App.vue menuOptions）与移动端抽屉（nav.ts NAV_ITEMS）是两套菜单数据源，v5.8.0 只加了移动端一套，PC 端菜单缺「生图平台」入口（直接访问 #/platforms 可用）。现已两端同步。

## v5.8.3（紧急修复：打包清单缺失 platform_store.py / nai_client.py）

- build_zip.ps1 为显式文件清单模式，v5.8.0 新增的两个平台模块未同步加入清单——导致已发布的 v5.8.0~v5.8.2 包内缺失 platform_store.py 与 nai_client.py，生图平台接口/分流在用户侧全部不可用。
- 已将两个模块加入打包清单并重新打包；新增顶层模块今后必须同步更新该清单。

## v5.8.2（紧急修复：独立 WebUI 全部接口报错 / 剧情档案不可用）

- v5.8.1 引入严重回归：给 StandaloneWebUI.__init__ 添加平台存储字段时，把 _platform_store 方法错误插入到 __init__ 中间，导致 self._api（WebUIApi 实例）与 self._request_lock 等关键初始化变成死代码——独立 WebUI 所有 API 报 "'StandaloneWebUI' object has no attribute '_request_lock'"，剧情档案等页面全部不可用。
- 修复：__init__ 恢复完整初始化顺序，_platform_store 方法移至 __init__ 之后。

## v5.8.1（第三方生图平台用户白名单：默认仅管理员可用）

- 每个平台条目新增 allowed_users（可用用户列表）：空 = 仅管理员可用；非空 = 管理员 + 名单内用户。
- 无权限用户调用时静默回退 ComfyUI 出图（日志记录，普通用户无感）；管理员/白名单用户正常走第三方平台。
- WebUI 平台编辑弹窗新增「可用用户」输入（逗号分隔 QQ 号）。

## v5.8.0（多平台生图第一期：NAI / OpenAI 兼容 / 自定义 HTTP 平台接入）

- 插件不再仅限 ComfyUI：新增「生图平台」体系，ComfyUI 失联时可切换第三方平台出图（方案见 docs/multi-platform-image-plan.md）。
- 三类平台：NAI（参考 API 或中转站）、OpenAI 兼容（参考 / newapi 中转 / 聚合平台，/v1/images/generations）、自定义 HTTP（URL + JSON 模板 + 响应提取，实验性）。
- WebUI 新增「生图平台」页：当前平台切换、平台卡片管理（增删改/启用）、画师串预设、跨平台负面词模板；数据存 data_dir/image_platforms.json（独立 WebUI 与内嵌页双侧桥接）。
- 图库 images 表新增 platform / model / negative / extra 列（自动迁移）；ComfyUI 出图归档补记负面提示词（历史疏漏修复），大图详情新增「平台/模型」「负面词」展示。
- comfyui_draw 工具新增 platform 参数（LLM 可临时指定平台，工具描述说明各平台能力差异）。
- 出图分流：active_platform 非 comfyui 时自动走第三方链路，归档/NSFW 检测/图文消息与 ComfyUI 链路同构；第三方平台自动忽略 LoRA/工作流/图生图参数。

## v5.7.7（收紧 trigger_words 使用门槛，修复多 LoRA 时触发词不追加）

- v5.7.6 的描述引导导致部分模型过度执行：不查触发词就传空字符串/只传单个 LoRA 的部分触发词，多 LoRA 时触发词大面积丢失。
- 工具描述改为「默认绝不传 trigger_words」：仅当已通过 comfyui_loras 看到触发词原文且存在与用户要求明确冲突的词时才允许传；禁止传空字符串；多 LoRA 必须合并全部触发词再筛选。
- 新增日志：LLM 显式传入筛选触发词时记录原文，便于排查。

## v5.7.6（LLM 画图时可按需求筛选 LoRA 触发词，修复换装被触发词服装词顶回）

- 问题：LoRA 触发词（多为 C 站抓取）常混有服装/配饰词（white dress、black gloves 等），插件此前启用 LoRA 后无条件全量追加，用户要求换装时服装词仍被带进去，画错衣服。
- comfyui_draw 新增 trigger_words 参数：LLM 画图时（已通过 comfyui_loras 看到触发词）可按用户本次需求筛选——剔除与要求冲突的词、只传角色/画风核心特征词；传空字符串表示一个都不追加。
- 不传该参数（/draw 指令、伴侣插件、表情包等路径）行为完全不变，仍全量自动追加。
- comfyui_draw / comfyui_loras 工具描述同步增加触发词冲突的判断引导。

## v5.7.5（大图详情新增「下载原图」按钮）

- 大图详情操作区新增「⬇ 下载原图」：点击下载归档原图字节，文件名 anima_出图时间_sha前8位.ext。
- 独立 WebUI：直接拉 /img/{sha} 原图直链（浏览器原生加载的同一份字节）。
- 内嵌页：后端 gallery_image 新增 raw=1 参数，返回原图 base64（不经 1600px 缩放、不经 JPEG 重编码），下载与独立页一致为原图。

## v5.7.4（修复：模型无视劝退文本、comfyui_draw 空转十几轮烧 token）

- 实测部分模型（角色扮演人格）会无视「硬终止」劝退文本，同轮连续调用 comfyui_draw 13+ 次（一次还并行发 10 个），每轮劝退文本反而烧 token。
- 新增熔断：重复调用超过容忍次数后，插件先主动给用户发一条收尾消息（避免「图发完就哑了」），工具再 return None —— AstrBot 的 tool_loop_agent_runner 对 None 返回会直接终止整个 Agent Loop，不再进行下一轮 LLM 推理，彻底止损。
- 第一次拦截仍返回文本给模型体面收尾的机会；只有执拗空转才触发熔断。同一轮并行发起的其余重复调用不重复发消息。

## v5.7.3（修复：自定义工作流 SaveImageExtended 等输出节点「未找到输出图片节点」误报）

- comfyui_client.extract_images 兜底兼容 SaveImageExtended、KJNodes Image Save 等自定义保存节点的任意输出字段名（如 saved_images/image/imgs），并扫描任意含 filename 的图片列表，避免「任务完成但未找到输出图片节点」误报。
- 出图「无图」失败时新增区分日志：若是 ComfyUI 任务本身节点报错（典型如放大模型 4x-UltraSharp 缺失导致 ImageUpscaleWithModel 失败），会打印具体报错（exception_message / node_id / node_type），便于定位是工作流/模型问题而非插件问题。

## v5.7.2（图库记录补全：工作流/LoRA(权重)/CFG/步数 且大图详情可见）

- 图库归档补全采样与 LoRA 信息：新增 cfg、steps 两列（带迁移 ALTER TABLE，旧库自动补列），归档时从工作流 JSON 提取 steps/cfg 写入；LoRA 由原先仅存名称列表改为存「名称 + 权重」字典列表（archive_image 的 loras 字段）。
- 大图详情（图库 ImageViewer）新增展示 LoRA（含权重，兼容旧数据仅名称列表）、CFG、步数三行，与已有的工作流/尺寸/Seed/Denoise/提示词并列。

## v5.7.1（修复：工作流/LoRA 本地图片上传封面损坏——base64 未去 dataURL 前缀）

- 修复本地图片文件上传封面（拖拽 / 选择文件）无效的问题：前端 readAsDataURL 返回带 `data:image/jpeg;base64,` 前缀的 dataURL，后端 lora_upload_image 直接 base64 解码未去前缀，导致前缀字母被当 base64 解出损坏数据（封面裂图/解码失败）；而「输入链接下载」走 lora_fetch 的 direct_image 分支不受影响。现后端解码前兼容去掉 dataURL 前缀。

## v5.7.0（C 站 LoRA 抓取：401/403 提示区分「未配置 key」与「key 无效」）

- 优化 C 站 LoRA 抓取（lora_fetch）的 401/403 错误提示：原提示一律说「匿名请求被拒」，导致用户已配置 civitai_api_key 仍看到同一句话而困惑。现根据运行时是否真正读到 key 区分：已读到 key 则提示「key 无效 / 已过期 / 被代理剥离 Authorization 头，请到 C 站重新生成」；未读到 key 才提示「匿名请求被拒，请填写 civitai_api_key」。便于跨机器排查根因。

## v5.6.41（skill：多人各用角色 LoRA 时，触发词须放进对应角色括号，避免全局追加串味）

- 在 `skills/comfyui-draw/SKILL.md` 的「画多人」节补充：某角色用了角色 LoRA，其触发词必须写进该角色自己的括号分组（`(charA_trigger, 外观:1.2)`），否则插件自动把启用 LoRA 的触发词全局追加到 prompt 末尾、多人时会串到其它角色身上。插件对「已存在于 prompt 的触发词」不再重复追加，故分组写法即可绑定到对应角色。

## v5.6.40（skill：多人绘制提示词技巧补强——动漫括号须英文、权重上限、站位软约束、禁 solo）

- 打磨 `skills/comfyui-draw/SKILL.md` 的「画多人 / 多人场景」节：明确动漫模式括号分组必须写英文标签（含中文会被 danbooru 翻译丢权重）、分组权重 1.1~1.3 别超 1.5、站位标签是软约束（Anima 单 positive 无 Regional）、多人禁写 `solo`。

## v5.6.39（skill：新增「画多人 / 合照」提示词技巧——计数标签 + 每角色分组，规避融脸）

- 在 `skills/comfyui-draw/SKILL.md` 新增「画多人 / 多人场景」专节：教 LLM 画两人及以上时先用 `2girls` / `1boy 1girl` 等计数标签声明人数，再用 `(角色描述:权重)` 给每个角色独立分组、避免特征融合，并附互动/构图标签与避坑示例。

## v5.6.38（WebUI：封面/LoRA 封面上传前压缩，规避反代 413）

- 封面/LoRA 封面上传（`useCover`）先在前端把图片压缩到最长边 512px、JPEG 质量 0.85 再上传，规避反代「413 Request Entity Too Large」。压缩失败（非位图 / GIF 动图）时回退原图直传，不阻断上传。
- 顺带：`readAsDataURL` 参数类型 `File` → `Blob`；`fetchUrl` 去掉前端 http(s) 前缀校验（改由后端统一校验）。

## v5.6.37（图库：存量表情包/漫画图补打标签命令 + 澄清分类按 tag 筛选）

- **现象**：图库里「表情包 / 漫画」分类按钮（及按标签搜索）筛不出旧表情包图，用户怀疑「生图没存所用工作流信息」。
- **澄清**：生图时 workflow 字段**有存**（`_do_draw` 归档用 `wf.get("name")`，即工作流 name）；图库分类筛选是按 **tag（表情包/漫画）** 而非 workflow 名。表情包生图成功后会自动打 `表情包` / `漫画` 标签（T6 自动打标，见 main.py 归档处 `comic_feature` → `add_tags`）。
- **根因**：自动打标是后来加的功能，在此之前生成的存量表情包图 `image_tags` 表里没有标签，导致按 tag 的分类/搜索筛不到（**新图不受影响，能直接搜到**）。
- **新增**：`/图库 补标`（别名 `补打标签` / `retag`）命令，以及 WebUI 图库页的「补标表情包/漫画」一键按钮（二者复用同一 `_gallery_retag` 逻辑）。按各图所用工作流是否为漫画类（prompt_slots / boogu_node / kind=comic）给存量图批量补 `表情包` / `漫画` 标签（`add_tags` 幂等，重复执行无害）。补标后分类按钮与按标签搜索即可命中。
- 用法：图库页点「补标表情包/漫画」按钮（或聊天发 `/图库 补标`），返回「表情包 X 张、漫画 Y 张」；之后点「表情包 / 漫画」分类或按标签输入「表情包」即可筛选。

## v5.6.36（WebUI 新功能：工作流与 LoRA 库新增关键词搜索）

- **背景**：工作流 / LoRA 越加越多，之前只能靠翻页 + 底模/分类筛选，找一个要翻半天。
- **工作流页**：筛选区新增搜索框，匹配 **名称 / 别名 / 底模 / 绑定服务器 / 工作流文件名 / 默认 LoRA 文本**，与既有「文生图 / 表情包·漫画」类型筛选**叠加生效**。
- **LoRA 库页**：筛选区新增搜索框，匹配 **名称 / 别名(keywords) / 分类 / 模型文件名 / 触发词 / 描述 / 底模**，与既有「底模 / 分类」筛选**叠加生效**。
- 两处均为**前端即时过滤**（列表数据本就一次性全量加载，无需后端改动）：输入即筛、大小写不敏感、支持一键清空（`clearable`）；有搜索词时实时显示「匹配 N / 总数 M 条」。
- 搜索无结果时，空状态提示会带上具体搜索词（如「没有匹配「xxx」的 LoRA。」），不再笼统显示「暂无」。
- 移动端适配：搜索框窄屏自动占满一行，不挤压筛选按钮。

## v5.6.35（紧急修：v5.6.34 引入回归——群聊 send 失败时闸门不计数，导致模型无限自动重画）

- **现象**：群聊里说一句「有点不对，再来」后就停不下来，机器人一直自己画、还不断给自己加约束条件改 prompt；私聊基本正常。
- **根因（v5.6.34 回归）**：v5.6.34 为修「谎报已发送」，把 `_draw_run_hit()` 从 `event.send()` 之前移到了「send 成功才执行」的 `else` 分支。但群聊 `event.send()` 失败概率远高于私聊（风控 / 限流 / 掉线），一旦 send 抛异常，闸门计数 `ok` 就**永远不 +1** → `ok >= per_run_max_calls` 永不成立 → 单轮出图闸门彻底失效 → 模型每次调用都放行，无限重画。
- **改法**：把「本轮已出图」的计数依据改回**【图已生成】**而非【发送是否成功】——图一旦生成，算力已消耗、图也已入库；发送成败只决定**返回给模型的文案**（保留 v5.6.34 的如实反馈，不再谎报「已发送」），**不参与闸门计数**。文生图 `llm_draw`、后台续画 `_draw_continue`、图生图 `llm_img2img` 三处统一修正。
- 同时去掉失败文案里「我会重新给你出一张」这句（会被模型理解成「可以立刻再调一次」而继续重画），改为明确要求「先结束本轮回复，等用户再次明确索要时再处理」。

## v5.6.34（修：图没发出去却被当成「已发送」——系统不知道发送是否成功，导致反复重试/被闸门拦回）

- **现象**：出图后用户实际没收到图，但模型坚持说「图已发给你」；用户催或重试时又被单轮闸门按「本轮已出图」拦回，观感像「一直在重试 / 卡住」。
- **根因**：三处 `event.send()` 的发送结果被丢弃——
  1. 文生图 `llm_draw`：`_draw_run_hit(event)` 写在 `event.send()` **之前**，`send` 抛异常只 `logger.warning`，返回值仍宣称「✅ 已成功发送」；
  2. 后台续画 `_draw_continue`：同样先 hit 再 send，失败只记日志；
  3. 图生图 `llm_img2img`：`_draw_run_hit(event)` 在循环后**无条件**调用，完全不看 send 结果。
  结果：图片发送失败（协议端掉线 / 风控 / 超时）时，插件与模型都以为成功，用户看不到图；而「本轮已出图」额度已被占用，后续重画被闸门拦住。
- **改法**：三处发送点统一改为——`event.send()` **成功才** `_draw_run_hit(event)`，失败则累加失败计数（`_send_fail` / `_send_fail2`）；返回值新增「发送失败」分支，如实告知模型「图已生成并入库，但发送到聊天窗口失败 N 张」，并明确要求**不要说「已经发给你了」**、不要改用 `send_message_to_user` / `pc_send_current_media` 自行发送。
- 附带效果：发送失败不再占用「本轮已出图」额度，用户再次索要时可正常重新出图，不会被闸门拦回。

## v5.6.33（修：表情包字体退回系统默认宋体（丑）+ 文字过小——前两版「矫枉过正」回摆）

- **现象**：出图（boogu 加字层）大概率是系统默认字体、很丑；且气泡文字很小。
- **根因 1（字体丑）**：v5.6.16 把 `DEFAULT_BOOGU_SUFFIX` 的风格锁整体删除，字体完全交给 LLM 现编；LLM 不写字体时，boogu 会退回系统默认宋体/僵硬印刷体。
- **根因 2（字太小）**：v5.6.5 为修「巨大字溢出」把字号规则改成「整体偏小、宁小勿大」，并写进 `BOOGU_BUBBLE_CATALOG` 各样式 desc，矫枉过正——LLM 照抄目录就得到小字。
- **改法**：
  - 字体：`DEFAULT_BOOGU_SUFFIX` 加回硬约束——必须使用「手写感或卡通感艺术字体」（圆润卡通体/粗黑体/手写体/毛笔体），**严禁系统默认宋体、细等线体或僵硬印刷体**；具体哪种仍由 LLM 按情绪自选（不锁死成一种，保留多样化）。
  - 字号：规则从「宁小勿大」改为「以清晰醒目为准、**宁大勿小**」：≤4 字大字醒目、5-8 字中等偏大、>8 字中等并换行；保留「绝不溢出」硬约束，但在不溢出前提下尽量写大，禁止用「很小/细小」。
  - 字体在 hint / 目录 / 技能文档三处统一升级为「★必填，漏写视为错误」，杜绝 LLM 省略字体。
  - `BOOGU_BUBBLE_CATALOG` 各样式 desc 中的「整体偏小 / 中等偏小」同步改为「适中偏大 / 中等偏大」（底部字幕条保持「整体适中」以免抢眼）。
  - `skills/boogu-meme-bubbles/SKILL.md` 同步更新字号与字体规则。
- 注：只改提示词层（boogu 自然语言指令），不涉及渲染代码；若个别情绪（如内心 OS 细线）觉得偏大，可再按样式微调 desc。

## v5.6.32（修：出图后图片被连发两次——插件发一次 + 模型按返回路径重发一次）

- **现象**：`comfyui_draw` 出图成功后，聊天里出现同一张图两次（插件在 01:32:47 已发，模型在 01:32:53 又用 `send_message_to_user` 带着返回里的本地路径重发）。
- **根因**：`main.py` 成功返回值把图片本地路径直接给了模型（原为防模型乱造路径），但模型会拿真路径再用 `send_message_to_user` 把已发的图重发一遍。
- **改法**：成功返回值**不再附带本地路径**，并明确禁止调用 `send_message_to_user` / `pc_send_current_media` 重发、禁止 `astrobot_file_read_tool` 读取。插件照常自己发图；模型没路径就物理上无法重复发送。文生图（`_do_draw`）与图生图（`_do_img2img`）两处同步修改。
- 注：模型另会调 `astrobot_execute_shell` 去 `tail comfyui.log` 验证属其自身行为，与重复发图无关，未改。

## v5.6.31（诊断增强：「未配置 model_name」也打印全局库命中情况）

- 在「启用 XX → 未配置 model_name」的 WARN 后追加诊断：打印全局库是否含该名、库内 model_name 是否已填。用途：一锤定音区分三种情况——
  ① 库含=否 → 该 LoRA 名字根本不在全局 LoRA 库（需去库里加条目）；
  ② 库含=是、model_name=空 → 库条目里 model_name 真为空（去填上真实 .safetensors 文件名）；
  ③ 库含=否 且索引键数极少（配合 v5.6.29 的「找不到」诊断）→ 旧代码未重载。
- 注：精确名 + 已配 model_name 仍报该 WARNING，几乎可断定跑的是旧 v5.6.27 代码（索引残缺，`_loras_of` 读不到库配置）。

## v5.6.30（修：预设 LoRA 仍报「未配置 model_name」——即使配了也读不到）

- **现象**：用户在全局 LoRA 库里已给每个 LoRA 填好 model_name，但出图仍 WARN「启用 XX → 未配置 model_name，节点沿用工作流默认文件」。
- **根因**：上一轮（v5.6.27）的 `_lora_lib_index` 因 `return` 缩进错写在 for 循环内，索引只含库中**第一个 LoRA**，`_loras_of` 用 `lib.get(name)` 匹配工作流预设 LoRA 时几乎全部 None → 走 else 分支、`model_name` 永远空 → 全报「未配置 model_name」。即配置正确、旧代码根本没去读。
- **改法**：① 续 v5.6.28 把索引补全；② `_loras_of` 精确/别名命中不上时，再用 `workflow_builder._lora_name_matches` 做前缀/版本后缀模糊匹配兜底，工作流预设名与库名有微小差异也能取到 model_name。
- **结论**：用户若已配置 model_name 仍报该 WARN，几乎可断定跑的是旧 v5.6.27 代码（索引残缺）——重装 v5.6.30 并重启即可。

## v5.6.29（诊断增强：LoRA 找不到时打印索引键数，便于确认是否旧代码在跑）

- 在「全局 LoRA 库里也找不到该名称」的 WARN 后追加诊断：打印全局 LoRA 库索引的键总数、是否含本次请求名、前 8 个样例键。用途：若重装后仍然报「找不到」，看诊断里『含『菲比啾比』=否』且键数很小（如 1），即可判定是**旧版本代码仍在运行**（未重装/未重启），而非数据问题；若键数正常但仍不含，才是配置名不匹配。

## v5.6.28（修：v5.6.26 引入的 _lora_lib_index 只建了第一个 LoRA 的索引）

- **现象**：agent 行为已正确——`comfyui_loras` 查到「菲比啾比」并带精确名传 `loras:['菲比啾比']`，但出图仍 WARN「全局 LoRA 库里也找不到该名称」、未注入；连带工作流预设 LoRA（如梦/天光02 等）也解析不到 model_name，一堆「未配置 model_name，沿用默认文件」。
- **根因**：v5.6.26 改写的 `_lora_lib_index()` 里，`return idx` 缩进错写在 `for l in self._lora_library():` 循环**内部**，索引只建了库中**第一个 LoRA** 就返回，其余 LoRA（含用户请求的菲比啾比）全部不在索引里 → 出图补全 `lib.get(名称)` 永远 None → 不注入。
- **改法**：把 `return idx` 正确提到函数层级（遍历完所有 LoRA 后再返回）。现在索引含全部 LoRA 的名称+别名（含小写键），出图补全能正常命中并注入真实 model_name。

## v5.6.27（修：LoRA 别名大小写不匹配 + 用户纠正被当成表情包台词）

- **现象 1（大小写）**：用户配置的别名是小写 `q版菲比`，agent 用大写 `Q版菲比` 填进 loras，仍报「找不到该名称」。
- **根因 1**：`_lora_name_matches` 与 `_lora_lib_index` 的匹配是大小写敏感的；`Q版菲比` ≠ `q版菲比`。
- **改法 1**：`_lora_name_matches` 改为大小写不敏感（两端 lower 后再比精确/前缀/去版本后缀）；`_lora_lib_index` 的索引同时写入小写键。现在 `Q版菲比`/`q版菲比`/`phoebe_chibi` 等任意大小写/别名都能命中。
- **现象 2（指令当台词）**：用户说「但是菲比啾比，你没有用lora」纠正后，agent 重新出图，气泡里竟写着「但是菲比啾比，我没有用lora」——把用户的纠正原话塞进了表情包台词。
- **根因 2**：`comfyui_comic` / `comfyui_meme_img` 把**原始用户消息**（`event.message_str`）当 `user_text` 传给漫画造词 LLM；而 `comic._gen_comic_prompts` 里 `_raw = user_text or scene`，于是纠正语句被当成「想法/台词素材」写进气泡。
- **改法 2**：`comfyui_comic` / `comfyui_meme_img` 改为——**有显式 prompt（画面描述）时，`user_text` 取 prompt**，原始消息仅在没给 prompt 时才兜底。纠正/指令类内容不再泄漏进气泡台词。
- **附带（工具文档）**：`comfyui_draw` / `comfyui_comic` 的 `loras` 参数说明加硬规则——用户只要提到某 LoRA 名/别名（含「用XX lora画」「你没用lora」「重新画」等纠正），都必须先 `comfyui_loras` 取规范名再填 `loras`；LoRA 名只写进 prompt 只是触发词、不会加载权重文件。

## v5.6.26（修：LoRA 用别名传入时匹配不到、导致未注入而乱画）

- **现象**：agent 经 `comfyui_loras` 查到 LoRA（如「菲比啾比」别名 `phoebe_chibi`）后，把别名填进 `comfyui_draw` / `comfyui_comic` 的 `loras` 参数；但出图时插件报「工作流未引用且全局 LoRA 库里也找不到该名称」，LoRA 不注入，角色长歪/乱画。
- **根因**：①全局 LoRA 库的「别名 / keywords」字段用 `||` `&&` `()` 当分隔符与注释（如 `phoebe_chibi || 菲比丘比 && phoebe (角色&&画风lora)菲比啾比`），而 `_lora_library()` 只按逗号切，把整串当成一个别名；②出图补全/触发词/常驻预设等处按 LoRA 的 `name`（显示名）建索引，不认别名。`comfyui_loras` 能查到只是因为它做子串模糊匹配，出图补全是精确 key 匹配，故漏。
- **改法**：
  1. 新增 `_split_lora_aliases()`：按逗号/竖线/`&`/斜杠/顿号/空白切分，并剥掉圆括号/全角括号内的注释，把别名拆成干净的独立 token（`phoebe_chibi` / `菲比丘比` / `phoebe` / `菲比` 等）。
  2. 新增 `_lora_lib_index()`：按「名称 + 全部别名」建索引。
  3. 出图补全（`main.py` LoRA 注入段）、常驻预设（名为 0）、触发词追加（`enabled` 后补 trigger_words）、`_loras_of`、以及 `/lora` 指令开关，全部改用别名感知索引。
- **效果**：agent 用 `comfyui_loras` 返回的任何别名（或显示名）填 `loras` 都能正确定位并注入，触发词也会一并追加，角色不再乱画。

## v5.6.25（优：所有出图强制带「高质量提示词前缀」）

- **目标**：用户反馈出图「单调 / 丑」，希望每张图都好看。增加一份固定的画质前缀，让每次生图都稳定带上，不依赖用户口头提「画质」。
- **画质前缀（动漫 / 二次元）**：`masterpiece, best quality, ultra-detailed, highres, absurdres, intricate details, soft cinematic lighting, vibrant colors, refined anime style`；**真人 / 写实**对应：`最高画质, 超清, 8k分辨率, 极致细节, 电影级光影, 逼真`。
- **落到三处**：
  1. `skills/comfyui-draw/SKILL.md` 新增「画质前缀」章节，约束用户侧 LLM：所有 `comfyui_draw` / `comfyui_img2img` 正向提示词开头都固定加此前缀（表情包无需手加，节点 A 由插件自动套）。
  2. `comic.py` 表情包节点 A（draw）绘图指令补同一前缀——表情包图也精致。
  3. `main.py` 动漫提示词改写 LLM 补同一前缀——普通文生图经翻译改写后也带。
- **效果**：agent 驱动的画图（draw / img2img）与插件内部生成的表情包节点 A 提示词，都会以画质前缀起头，整体细节 / 光影 / 精致度提升，画面不再寡淡。

## v5.6.24（修：工作流 / LoRA 封面上传 413 Request Entity Too Large）

- **根因**：封面上传走 `useCover.uploadFile`，原图以 base64 塞进 JSON 直传，且反代（Nginx 默认 `client_max_body_size 1m`）
  对请求体有上限，原图稍大就被网关以 413「Request Entity Too Large」拦在插件之前，根本到不了后端。
- **改法（前端压缩，跟反代无关）**：`uploadFile` 上传前用 `<canvas>` 把图缩到最长边 512px、转 JPEG 质量 0.85
  再上传（多 MB 原图直接变 <100KB）；透明 PNG 先铺白底避免压成 JPEG 变黑；压缩失败（非位图 / GIF 动图）自动回退原图直传。
  拖拽上传与封面弹窗上传都走 `useCover`，一处改动全覆盖。
- **补充**：若你掌控服务器，也可在反代把 `client_max_body_size` 调大（如 20m）彻底放宽；两者不冲突。

## v5.6.23（优：danbooru 标签括号反转义 + 角色外观不再默认覆盖）

- **danbooru 标签括号反转义**：danbooru 角色/作品标签常带括号（如 `belle (zenless zone zero)`），
  `(` `)` 在 ComfyUI/CLIP 提示词里是注意力权重符号，不转义会被拆坏、权重大乱。`danbooru_client.search()`
  返回时自动把未转义的括号反转义成 `\(` `\)`；skill 也要求走 MCP 路径时手动反转义。
- **角色外观默认不覆盖**：角色 tag + 作品 tag 已锁定角色完整外观（发色/瞳色/服装/体型），
  skill「角色/作品处理顺序」改为明确禁止再叠加 `blue_hair` / `long_hair` / `white_dress` / `blue_eyes`
  等外观标签，只取「角色专有 tag + 作品 tag」；只有用户明确要改某外观（如「染粉发」）才追加那一项，
  避免把角色原形象覆盖成四不像。无具体角色、泛化人物时外观由模型/LLM 正常决定。

## v5.6.22（修：摘要打印节点 B 指令 + 节点 A 不再写文字/气泡）

- **摘要打印节点 B**：`_boogu_node_ids` 现在也读配置显式声明的 `boogu_node` 字段（节点 B 编辑指令节点），
  `comic_build_prompts_llm` / 摘要日志都能正确识别节点 B；绘图摘要里新增 `[boogu节点 {id}] {指令}` 行，
  实际注入的 boogu 自然语言指令现在会打印出来（兼容 `slot_values["boogu"]` 与 `boogu_{id}` 两种键名）。
- **节点 A 只画画**：两段提示词的「draw / positive_prompt」LLM 指令加硬约束——节点 A 只负责角色 / 表情 /
  动作 / 背景，绝对禁止写任何文字、对白、气泡、字幕、caption、speech bubble、white text 等内容
  （之前「四周留白给气泡」「白字气泡可读」等描述会诱导模型顺手把文字写进绘图提示词，导致重影/错别字）；
  文字与气泡一律由节点 B（boogu 编辑指令）负责。

## v5.6.21（修：boogu 节点识别不再扫文案——改按「配置声明 / class_type / 模型链路」判定）

- **根因**：v5.6.20 用「扫节点文案（保持参考图 / 对话气泡 等）」来兜底识别 boogu 节点，
  但文案本身就是要被 LLM 替换的指令，拿它当识别特征等于循环论证，且对没在默认文案里带这些词的
  节点会漏判 → 节点落回普通 vars 槽位、套用写死模板（带 bubble/bottom 的「底部的文字是""」）。
  表情包工作流是**两段**：anima 段（正向/负向提示词）+ boogu 段（编辑指令）。boogu 段没被识别，
  就只有 anima 段正常传、boogu 段一直吃模板。
- **改法（彻底不扫文案）**：boogu 节点判定只基于三种确定性信号，任一即接管：
  1. `prompt_slots` 里槽位显式 `"boogu": true`（用户已填节点 id，直接信配置）；
  2. 节点 `class_type` 命中 boogu（参考 `TextEncodeBooguEdit` 或含 boogu 的多合一节点）；
  3. 节点通过 `clip` / `model` 输入链路加载了 boogu 专用模型（CLIPLoader type=boogu，或
     UnetLoaderGGUF / UNETLoader 加载 boogu-edit 模型）——专兜「类名不含 boogu、配置也没标」的离谱多合一节点。
- **效果**：boogu 节点必被 `comic_write_slots_llm` 接管，LLM 现编整段编辑指令写入 `boogu_{节点id}`，
  `inject_slots` 覆盖写进节点（字段名按节点入口自适应：prompt / text / boogu_prompt / instruction），
  不再出现写死模板；anima 段与 boogu 段两条提示词都正常传入 ComfyUI。
- **注意**：若你的 boogu 槽位还没标 `"boogu": true` 且节点类名/模型链路都兜不到，请在该槽位加
  `"boogu": true`（你已经填了 node id，补这一行即可）。
- **配套（本次顺带）**：工作流配置新增独立 `boogu_node` 字段（boogu 编辑指令节点 id，如 `11`），
  表情包工作流配了它就「一次性生成两段提示词」——节点 A（绘图，走 `positive_node`）+ 节点 B（本节点，
  一整段自然语言加字指令），不再需要 `prompt_slots` 的气泡/底部清单；`_conf_schema.json` 与 WebUI
  编辑页（WorkflowsView / FeaturesView）已加上该字段及后半段写死宽高（boogu_width_node / boogu_width
  等），comic 工作流自动判定从「只看 prompt_slots」改为「`boogu_node` 或 `prompt_slots`」；
  `skills/comfyui-draw/SKILL.md`、`skills/boogu-meme-bubbles/SKILL.md`、`docs/comic-meme-design.md` 同步更新。

## v5.6.20（修：多合一节点仍走模板——改为不依赖类名，按「节点文本/槽位写法含 boogu 标记」兜底接管）

- **根因（续 v5.6.19）**：v5.6.19 仍只认 `class_type`（含 boogu / 显式 `"boogu": true`）。
  用户的多合一节点类名既不含 `boogu`、也没加 `"boogu": true`，所以检测依然返回空，
  槽位退回写死模板——且若插件没重载 comic.py，改动根本不生效（watchfiles 热更新只强制重载
  webui_api / standalone_webui，不重载 comic.py）。
- **改法（彻底不依赖节点类名）**：新增两类内容兜底识别，命中任一即视为 boogu 节点：
  1. `_node_text_is_boogu`：节点文本输入本身含 boogu 编辑指令标记
     （`保持参考图` / `对话气泡` / `字幕条` / `云朵气泡` / `气泡内写着` / `boogu` / `caption`）；
  2. `_slot_is_boogu_like`：槽位模板/提示/其指向节点的文本输入含上述气泡标记。
  这两类对「多合一节点 + 固定模板写法」的奇葩组合都能自动接管，用户**无需改工作流、无需知道类名**。
- **效果**：只要表情包/梗图工作流的 boogu 节点或槽位在写气泡/字幕自然语言，就改由 LLM 写整段指令，
  形状/位置/字体/描边/粗细随内容变化；底部字幕默认不加（见 `boogu_nl_hint`）。
- **重要**：comic.py 改动需**完整重启/重载插件**才生效（热更新不会重载 comic 模块）。

## v5.6.19（修：多合一 / 自定义 boogu 节点仍走固定模板——扩展 boogu 检测 + 入口字段自适应）

- **根因**：v5.6.18 只认 `class_type == "TextEncodeBooguEdit"` 来识别 boogu 节点。若用户用的是
  **多合一（all-in-one）/ 自定义 boogu 节点**（类名不是 `TextEncodeBooguEdit`），扫描返回空 →
  「LLM 写整段指令」接管逻辑永不触发，槽位退回渲染写死的 `template`（带 `{{{bottom}}}` 占位符），
  底部为空时渲染出 `底部的文字是""` 这类恶心模板文字，且气泡形状被锁死。
- **改法**：
  1. `_class_type_is_boogu` 扩展识别：命中 `TextEncodeBooguEdit` **或类名含 `boogu`** 的节点；
  2. 新增槽位级兜底声明 `"boogu": true`——`prompt_slots` 里给指向多合一节点的槽位加这个字段即可强制接管
     （针对类名识别不到的奇葩节点，最稳）；
  3. `_boogu_node_ids` 同时收集「类名命中」与「显式 `boogu: true` 槽位指向」的节点；
  4. 注入时字段名按节点实际入口自适应：优先用槽位 `field`，否则 `prompt`（参考节点）/
     `text`（多合一节点），且若该字段不在节点 `inputs` 里则回退到节点真实存在的文本入口
     （`text` / `prompt` / `boogu_prompt` / `instruction`），避免写进不存在的字段导致模板一直生效。
- **效果**：多合一 / 自定义 boogu 节点与参考节点一样，气泡/底部/字幕的【形状/位置/字体/描边/粗细】
  均由 LLM 按情绪现编；`boogu_nl_hint` 已规定「底部字幕默认不加」，所以用户说「不要底部文字」时
  LLM 整段指令里不会再出现空底部。
- **用法**：若多合一节点类名含 `boogu` 可免改直接生效；否则在该表情包工作流的 `prompt_slots` 里
  给对应槽位加 `"boogu": true`（及其真实入口字段名 `"field": "..."` 若不是 prompt/text）即可。

## v5.6.18（修：boogu 升级仍不触发——改为直接扫描工作流 boogu 节点，彻底绕开槽位配置）

- **根因续 v5.6.17**：v5.6.16/17 的 boogu 升级依赖「槽位的 `node` 指向 boogu 节点」判定
  （`_is_boogu_node`），但用户这个表情包工作流的 `caption` 槽位 `node` 没指到 boogu 节点
  （或对不上），判定返回 False → 升级分支从未触发，仍走 `_boogu_style_desc` 固定云朵气泡。
- **改法（彻底，与 prompt_slots 配置无关）**：新增 `_boogu_node_ids(wf)` 直接**扫描工作流里所有
  `TextEncodeBooguEdit` 节点**。无论槽位怎么配，造词时都为每个 boogu 节点生成 `boogu_{节点id}`
  整段指令，注入时统一把该指令写入节点 `prompt` 字段（字段名固定 `prompt`，不再误写 `text`），
  并跳过任何指向 boogu 节点的旧槽位（避免分字段文字写进错误字段）。
- **结果**：只要工作流含 boogu 编辑节点，气泡/底部/字幕的【形状 / 位置 / 字体 / 描边颜色 / 线条粗细】
  都由 LLM 按情绪与内容现编，不再被任何固定模板锁死；空文字时不再画空气泡。
- **摘要**：`【绘图·摘要】` 新增 `[boogu节点 {id}]` 行，直接显示真正发给 ComfyUI 的整段指令，便于核对。

## v5.6.17（修：boogu 槽位升级后气泡仍写死 / 仍画空气泡——注入字段写错，根本没覆盖节点）

- **真正根因**：v5.6.16 已把 boogu 槽位升级为「LLM 写整段自然语言」，但 `inject_slots` 写文本节点时
  默认用 `text` 字段，而 boogu 编辑节点（`TextEncodeBooguEdit`）的文字入口叫 **`prompt`**。
  于是 `set_text_node` 把 LLM 指令写进了节点**不存在的 `text` 输入**，ComfyUI 不认，
  工作流 JSON 里写死的 `prompt`（云朵气泡固定模板）一直原样生效——所以重载后气泡形状依旧不变，
  空文字时依旧画出空气泡。
- **改法**：boogu 节点注入时默认用 `prompt` 字段（非 boogu 文本节点仍用 `text`）。这样 LLM 现编的
  整段指令才会真正覆盖节点、到达 ComfyUI。
- **摘要同步**：`【绘图·摘要】` 的 `boogu指令` 对 boogu 节点也按「LLM 整段自然语言」渲染，
  日志现在能显示实际发给 ComfyUI 的整段指令（含随情绪变化的气泡形状），方便核对是否生效。
- 配套 v5.6.16 的改动（气泡外观改由 LLM 现编、去风格锁、修空气泡、修反馈污染）自此**才真正生效**。

## v5.6.16（修：boogu 提示词被写死——气泡形状/位置/字体不再固定，改由 LLM 按内容现编；并修「空气泡」与反馈污染）

- **根因**：上版把气泡外观（云朵气泡、右上角、圆润卡通体、可爱卡通风格）写死在 `_boogu_style_desc` /
  `DEFAULT_BOOGU_*` 里，boogu 槽若配成 `vars`（目录）模式，气泡永远是同一个云朵气泡，只有文字在变。
  这与「boogu 提示词应该 LLM 生成」的预期完全相反。
- **改法（零配置，用户现有工作流不用改）**：新增 `_is_boogu_node` 判定，凡是目标节点为
  `TextEncodeBooguEdit`（boogu 编辑）的槽位，**无论配成 `vars` 还是 `nl`，一律升级为
  「LLM 写整段自然语言指令」**——气泡的【形状 / 位置 / 字体 / 描边颜色 / 线条粗细】由 LLM 按情绪与
  内容现编（`boogu_nl_hint` 已要求多样化），不再锁死成固定气泡。
- **风格锁放宽**：`DEFAULT_BOOGU_SUFFIX` 去掉「整体可爱卡通风格，配色柔和明快，线条圆润」的固定风格，
  只保留「保持参考图其余部分 + 防错字」；外观交给 LLM 随内容变化（参考图本身已是可爱卡通，boogu 会保留）。
- **修「空气泡仍被画出来」**：`_render_nl_slot` 在某槽位没有任何实际文字时直接返回空串，boogu 不再画
  「空气泡 / 空字幕条」（上一版空文字仍拼出完整气泡形状指令）。
- **修反馈污染**：新增 `_feedback_note`——用户原话若是针对上一张图的修改意见（含「气泡多余 / 重来 /
  换一个 / 不对 / 去掉气泡」等），明确告诉 LLM 这是调整指令、不是表情包文字，避免把「气泡多余，重来」
  这类原话写进气泡 / 底部。

## v5.6.15（修：摘要 boogu指令 对 vars 模式工作流一直不打印——改为遍历所有槽位且始终打印）

- v5.6.12 加的 `boogu指令` 段只遍历 **nl 模式**槽位；用户常用的是 **vars 模式**工作流
  （bubble/bottom 直接回填文字），槽位被 `continue` 跳过，于是 `boogu指令` 整段永远不打印
  （与槽位是否为空无关）——这就是「说好的 boogu 提示词没出现」。
- 修正：摘要的 `boogu指令` 改为遍历**所有槽位**（nl / vars / template 都算），且无论是否为空都列出
  （空标 `(空/本次未生成，boogu 沿用工作流默认)`）。vars 槽位展示 boogu 实际收到的文字，
  nl 槽位展示「一致性锁+中段+风格锁」整段自然语言。
- 现在摘要恒为：
  ```
    槽位文字 : bubble=算了，我裂开了；bottom=精神状态堪忧
    boogu指令 :
      [bubble] 算了，我裂开了
      [bottom] 精神状态堪忧
  ```

## v5.6.14（修：bot 发「自己的」表情包时把用户活动当成 bot 的事——视角按主角区分）

- 上一版 v5.6.13 写死「角色=用户本人」，方向反了：bot 自己发的表情包（伴侣插件 proactive，
  source=「我会永远陪着你」）被强制成用户视角，结果把用户正在做的事（如「在上班」）当成了 bot 在做的事。
- 视角规则改为按主角区分的函数 `_perspective_rule(subject)`：
  - subject="user"（默认，用户自己要的表情包）：角色=用户本人（第一人称），如「我在上班→我还没下班」；
  - subject="bot"（bot 自己发的表情包）：角色=bot 本体（助手/伴侣本人，第一人称），
    写 bot 自己的状态/心情/陪伴（「我陪着你呢」），★绝不要把你(用户)正在做的事当成 bot 在做的事
    （用户在上班 ≠ bot 在上班），提到用户用「你」称呼。
- 由 source 自动判定：comfyui_meme_text / comfyui_meme_img 两个 LLM 工具在 source 为伴侣插件时
  传 subject="bot"，其余（用户指令/对话）传 "user"；comic_write_slots_llm / comic_build_prompts_llm
  新增 subject 形参（默认 "user"）并透传。

## v5.6.13（修：表情包把「我在上班」画成第三人称「它在上班」——加第一人称视角约束）

- 根因：造词 LLM 没有「角色=用户本人」的约束，用户用第一人称自述（如「我在上班还没下班」）
  时，气泡/画面被理解成旁观第三人称（「它在上班」），与用户想表达自己脱节。
- 新增共享规则 `_PERSPECTIVE_RULE` 注入两个造词提示词（comic_write_slots_llm /
  comic_write_prompt_slots）：表情包/漫画角色即正在说话的用户本人（第一人称），
  用户以「我/俺/本宝宝」自述时，角色去演绎该状态、气泡写成第一人称（「我还没下班」），
  绝不变第三人称旁观描述。
- 顺带：文生表情包的出图提示词沿用用户原话（如「我在上班还没下班」），角色即为用户化身。

## v5.6.12（摘要新增「boogu指令」：展示 boogu 实际收到的完整自然语言指令）

- 摘要在 `槽位文字`（原样值，如 `bubble=还没下班`）之下，新增 `boogu指令` 段：
  按工作流 prompt_slots 的 nl 槽位，经 `_render_nl_slot` 渲染 boogu 实际收到的
  「一致性锁(prefix) + 中段 + 风格锁(suffix)」整段自然语言，逐槽列出，便于核对气泡/底部到底发了啥。
- `槽位文字` 仍保持原样值、不做格式化包装（沿用 v5.6.9 的约定）。

## v5.6.11（修：bot 把气泡写成 text: 字段被剥离后「字段为空」——加确定性兜底）

- 根因（见 17:46 日志）：bot 把气泡文字写成段1 里的字段 `text: 还没下班`，
  `strip_bubble_field_from_prompt` 把它从段1 删掉了（正确），但内部 LLM 在「不要底部文字」语境下
  又把气泡槽也清空 → 摘要 `bubble=(空/不出字)`。v5.6.10 已修「不要底部→整图无字」，但 LLM 仍不可靠。
- 新增 `comic.apply_bubble_fallback`：**只要从 prompt 抽出了气泡文字(_bubble)，槽位气泡还空就强制填入**
  （按工作流 prompt_slots 的真实气泡槽键名），彻底杜绝「字段为空」。已在 comfyui_comic /
  comfyui_meme_img / 多图路线三条路径接入。
- 摘要（v5.6.9 起恒显槽位）此时会正常显示 `bubble=还没下班；bottom=(空/不出字)`，boogu 提示词可见。

## v5.6.10（修：只说「不要底部字幕」结果整图无字——气泡被 LLM 顺手清空）

- 根因：用户说「不要底部字幕」时，确定性禁用逻辑只禁用底部槽（正确），但内部 LLM 看到否定语气
  把整张图都弄成无字（气泡也被清空）。
- 修复：① `_nl_disable_notes` 在禁用底部时明确追加「气泡台词照常生成，不要因此不写气泡」，
  禁用气泡时同理「底部照常写」；② `boogu_nl_hint` 新增规则：只要「不要底部/不加旁白」只去底部、
  气泡照常，绝不整图无字，两者互不牵连。

## v5.6.9（修：摘要恒显槽位文字；想法类内容强制/优先用思考气泡）

- `main.py` 绘图摘要：只要是表情包/漫画工作流（配了 prompt_slots）就**永远列出「槽位文字」**，
  本次未生成槽位文字也标注「（本次未生成槽位文字，沿用工作流默认）」，不再静默整段消失。
- `comic.py` boogu 气泡样式：① 加强 `boogu_nl_hint`——内容像「心里嘀咕/自问自答/内心OS/对自己说话」
  时一律优先用【思考气泡】，不要用带尖尾巴的对话气泡；② 新增 `_detect_thought`：用户原话含
  「内心/OS/心想/寻思/琢磨/暗自/自言自语/脑补…」等强信号时，向内部 LLM 追加硬约束强制用思考气泡
  （一连串小圆泡、深灰手写体），约束同时注入 `comic_write_slots_llm` 与 `comic_write_prompt_slots` 两条路径。

## v5.6.8（回退 v5.6.7 的日志包装：槽位文字原样显示，不做格式化）

- 撤销 v5.6.7 给槽位文字加的「」书名号包装，摘要日志恢复为 `键=值` 原样显示
  LLM/指令传进去的槽位文字（值本身不做任何格式化处理）。

## v5.6.6（修：bot 把气泡文字写成 danbooru 字段塞进段1、且曲解问话当表情）

- `comic.py` 新增 `strip_bubble_field_from_prompt`：从段1(anima 绘图)提示词里剥离 bot 误写的
  「气泡文字字段」(`text:` / `Text:` / `bubble:` / `气泡:` / `文字:` / `台词:` 等) 与 boogu 形状描述
  (`cloud bubble` / `speech bubble` / `thought bubble` …)，并把字段里的文字抽出来转交槽位2(boogu 自然语言)。
  此前 bot 常把气泡文字写成 `...cute fluffy cloud bubble with soft pink border, text: 有点困了` 塞进段1，
  既污染绘图提示词(让 anima 画云朵气泡画错)，又没进到气泡——正是用户说的「槽位2要用自然语言不是字段」。
- `main.py` 三处调用点(`comfyui_comic` / `comfyui_meme_img` / `llm_draw` 自动路由)套用上述清理：
  段1 用干净提示词，抽出的气泡文字作为自然语言提示喂给内部 LLM 造词，确保槽位2 始终是自然语言。
- `skills/boogu-meme-bubbles/SKILL.md` 补充两条铁律：① `prompt`(段1/anima) 禁止写 `text:`/`气泡:` 字段与
  boogu 形状描述；② 用户问问题/评论上一张图(如「咋没有文字了」)是闲聊不是出图指令，不要原话当气泡文字做新表情。

## v5.6.5（表情包文字/气泡质量修复：小字自适应、多变、默认无底部、覆盖工作流默认提示词）

- `comic.py` `BOOGU_BUBBLE_CATALOG` 重写：去掉所有「超大/很大/大而醒目」固定字号，改为
  「字号随字数自适应、整体偏小、留内边距不溢出气泡」；边框/描边色跟随角色发色或情绪
  （愤怒→红、害羞→粉、平静→墨色）；气泡底色支持【半透明白 / 淡彩色半透明 / 仅描边无填充（透明背景）】。
- `comic.py` `boogu_nl_hint` 强化为硬规则：字号随字数自适应且宁小勿大、文字绝不溢出边缘；
  边框与背景必须多变（含半透明/透明）；旁白/底部字幕【默认绝对不加】（即使用户没提、即使工作流可能自带默认字幕）。
- `main.py` `comfyui_draw` 自动路由增强（根因修复）：除命中「表情包/漫画」意图外，只要用户显式选的
  工作流本身是「漫画/带字工作流」（配了 prompt_slots），就**强制生成槽位、覆盖工作流节点里写死的默认
  boogu 提示词**。此前走 `comfyui_draw` + `workflow='表情包'` 且不命中意图时不会造词，boogu 节点直接用
  工作流默认提示词，表现为「巨大字 + 永远有底部字幕 + 固定气泡」——正是用户反复吐槽的丑样子。
- `skills/boogu-meme-bubbles/SKILL.md` 同步：气泡目录更新为自适应小字 / 多变边框背景（含半透明）/ 底部默认不加，
  并注明插件已强制覆盖工作流默认 boogu 提示词。

## v5.6.4（修正：图生表情包只有 boogu 一段，无 anima 绘制段）

- `skills/boogu-meme-bubbles/SKILL.md` 修正两种流程的架构：直出 `comfyui_comic` 是一个工作流里
  「第一段 anima 绘制 + 第二段 boogu 加字」两段；**图生 `comfyui_meme_img` 是专门的 boogu 工作流，
  没有第一段（anima 绘图），只需一张参考图 + 一个 boogu 指令（修饰图 + 加气泡文字）**。
- 据此校正工具路由表、用法说明、LoRA 适用范围（LoRA 主要给直出 anima 绘制段；图生无 anima 段、风格来自参考图）、
  并明确「anima 绘图风格」一节只适用于直出。

## v5.6.3（表情包制作大师技能补全：anima 绘图风格 + LoRA 指引）

- `skills/boogu-meme-bubbles/SKILL.md` 补全「第一段 anima 绘图怎么画才好看的表情包」：
  表情夸张、构图留白（上半身/大头特写、四周留空给气泡）、背景简洁（simple background 以便白字气泡可读）、
  干净赛璐璐动漫风、带画质词；并补全「LoRA 怎么用」：`meme_text` 功能通常已配默认 LoRA/负向词（一般不用额外加），
  要特定画风/角色时先 `comfyui_loras` 查真实名称再填 `loras` 参数（支持 名称:权重），角色 LoRA 命中后勿重复用 danbooru 标签描述外形。
- `comic.py` 内部 LLM 造词提示补一句「绘图提示词」的表情包风格指引
  （详细英文 Danbooru 标签、表情夸张、留白、简洁背景、赛璐璐风），直接保证第一段出图质量，不只靠 skill 文档。

## v5.6.2（修正：表情包制作大师技能重写，讲清「一个工作流两段提示词」架构）

- 重写 `skills/boogu-meme-bubbles/SKILL.md`：上一版把「一个 ComfyUI 工作流里串起两段提示词」的本质写丢，
  写成一堆工具路由。现以核心架构为重：第一段 prompt = anima 绘制提示词（直出=文生图 / 图生=图生图+参考图），
  第二段 prompt = boogu 加气泡/文字提示词（自然语言指令）；直出 `comfyui_comic` 与图生 `comfyui_meme_img`
  共用同一套第二段 boogu 加字逻辑，区别仅在第一段怎么出图。并补上指令直填语法 `画面::气泡[::底部]`。

## v5.6.1（表情包气泡/制作流程升级：表情包制作大师技能 + 样式多样化）

- 新增专门技能 `skills/boogu-meme-bubbles/SKILL.md`（「表情包制作大师」）：覆盖本插件做表情包的完整流程——
  直出表情包 = `comfyui_comic`（anima 绘图 → 自动 boogu 加字）、图生表情包 = `comfyui_meme_img`
  （boogu 直接在参考图上加字，不重画）；并给出气泡/文字样式目录与 boogu 自然语言写法。
  `comfyui-draw` SKILL 与 `comfyui_comic` 工具描述均已指向该技能。
- 气泡/文字样式多样化：`comic.py` 的 `BOOGU_BUBBLE_CATALOG` + `boogu_nl_hint` 强化——按情绪自动选样式
  （云朵 / 圆角对话 / 思考OS / 爆炸 / 尖角 / 无气泡白字黑边 / 放射爆裂等），不再千篇一律的云朵气泡；
  用户指定样式（如「用爆炸气泡」「不要气泡」）优先满足。
- 旁白（底部字幕条）默认不加：绝大多数表情包只有气泡台词，仅吐槽 / 真相总结 / 用户明确要字幕时才加
  （`boogu_nl_hint` 与 `comfyui_comic` / `comfyui_meme_img` 槽位提示同步约束）。
- 气泡细节可变化：边框/描边颜色可跟随角色发色或情绪色（愤怒→红、害羞→粉），线条粗细随情绪
  （大喊粗 / 温柔细），字号随重要性（强调大 / 轻语气中等偏小），不再固定深棕/黑描边 + 超大字。

## v5.6.0（新增：图文消息 —— 文字与图片合成一条发送）

- 新增「图文消息」：出图时可把一段文字与图片合成**一条**消息发出（原先是"一句话 + 一张图"两条）。
  底层用 AstrBot 的 `event.chain_result([Plain(...), Image(...)])`；QQ（aiocqhttp）会把整条链合成一次
  dispatch，即真正的一条消息（链里含 Node/File 时才会被拆开，本插件不涉及）。
- **AI 工具**：`comfyui_draw` / `comfyui_comic` / `comfyui_meme_img` / `comfyui_img2img`
  新增 `caption` 参数，由大模型自己决定配什么话（如「给你画好啦～」），插件随图发出。
  文档里已明确约束：配文随图发出后**不要在后续回复里重复说一遍**（否则用户看到两遍）。
  一次出多张时配文只加在**第一张**上，避免同一句话重复 N 遍。
- **指令**（`/draw`、`/画`、`/表情包` 等）：没有 LLM 配文，沿用「出图完成小报告」
  （`show_draw_report`），开启后报告会并进图片那条消息，不再单独发一条。
- 新增配置 `image_caption`：`enabled`（总开关，默认开）、`merge_draw_report`（报告并入图片消息，默认开）、
  `max_caption_chars`（配文最大字数，默认 200，超出截断，0=不限）。
- 重要修正：图文链显式置 `use_t2i_ = False`。否则若 AstrBot 全局开启「文本转图片」且配文超过
  t2i 字数阈值，框架的 t2i 装饰阶段会把整条链**替换成配文的渲染图**，导致生成的图片被丢弃。

## v5.5.6（修复："不要发表情包"被当描述语 & 气泡/底部文字搞反）

- 修复「说不要发表情包，还是出表情包且把它当描述语」：意图识别 `is_comic_intent` 原先是裸子串匹配，含"表情包"三字即判为想要表情包。现改为**否定词感知**——"不要发表情包/别发梗图/no meme"中的关键词不计入命中（只认否定词距关键词 ≤2 字，"别人在做表情包"这类不误伤）；同时新增 `strip_comic_negations`，把"不要发表情包"这类元指令从画面提示词中剔除，不再被当成描述语。v5.5.5 的"按用户要求禁用槽位"也因此真正生效（此前变量名匹配失败）。
- 修复「底部文字和气泡文字搞反」：根因是 `slot_var_hint` / `_var_category` 用**裸等值匹配** `"bubble"/"bottom"`，而真实配置变量名是 `bubble_text`/`bottom_text`（见 docs），全部落空、LLM 只拿到"该槽位应写的文字"这条无语义的兜底提示。现改为**子串匹配**（先判 bottom，避免 bottom_caption 被误吃），并把语义讲清楚：气泡=画面内白色气泡框、角色亲口说的第一人称台词；底部=画面最下方字幕条、旁白吐槽/真相总结。另新增 `slots_few_shot`，按实际变量名生成"气泡/底部"对照示例喂给 LLM。

## v5.5.5（表情包文字修复：尊重"不要底部旁白" + 旁白/气泡更短）

- 修复「让用户不要写底部旁白仍会写」：`comic.py` 新增 `_detect_disabled_slots`，用纯文本规则识别用户「不要底部/不加旁白/no bottom caption」等指令，命中后**确定性强制清空该槽位**（不依赖 LLM 是否听话），并在造词提示词里加强提醒。覆盖 `/表情包llm`、`/图生表情包llm`、comfyui_comic/comfyui_meme_img 工具及路由重定向全部路径。
- 旁白/气泡更短：`slot_var_hint` 收紧为 底部旁白 建议 ≤6 字、最多 10 字；气泡台词 建议 ≤8 字、最多 12 字；系统提示强调「文字务必简短，宁短勿长」。

## v5.5.4（v5.5.0 指令拆分：直填与 LLM 解耦 · 架构重构）

本期落地 v5.5.0 规划的功能集（指令拆分 + 表情包/漫画逻辑解耦重构），按 T1→T7 推进：

- **T1 配置/助手**：`_conf_schema.json` 工作流元素新增 `kind` 字段（draw|comic，默认 draw）；新增顶层 `special_features` 列表（key: meme_text/meme_img/comic，含 name/workflow/default_lora/default_negative/enabled）。新增助手 `_workflow_kind` / `_feature_by_key` / `_resolve_comic_workflow`（含校验，非漫画工作流报错停住），旧 `default_comic_workflow` 会在未配置任何功能时自动迁移出一条 meme_text。
- **T2 逻辑抽离**：表情包/漫画逻辑整体迁到新模块 `comic.py`（_normalize_prompt_slots / _render_slot_template / _auto_comic_workflow / _comic_write_slots_llm / _comic_build_prompts_llm / 槽位注入 / 功能解析），`main.py` 仅留薄封装。槽位注入改为 `comic.inject_slots`。
- **T3 指令重写**：`/表情包 画面::气泡[::底部]`（直填，不翻译、不调 LLM，无 :: 报错提示用法）、`/表情包llm`（AI 造词）、`/图生表情包`（需附图）、`/图生表情包llm`（附图+AI）。四条都按 `special_features` 功能解析工作流，`--wf` 优先；非漫画工作流报错停住。旧别名（`表情`/`漫画`/`comic`/`图生表情`）保留。
- **T4 聊天工具**：`comfyui_comic`（文生表情/漫画）描述指向 special_features 的 meme_text/comic；新增 `comfyui_meme_img`（图生表情包，必填 image，走 meme_img 功能）。路由重定向（用户说"画个表情包"时误选 comfyui_draw 会重定向到漫画工作流）保持。
- **T5 WebUI**：WorkflowsView 加 `kind` 选择器 +「全部/文生图/表情包·漫画」筛选，prompt_slots 仅漫画类显示；新增 FeaturesView（三张功能卡，绑定工作流/默认 LoRA/启用）；GalleryView 顶部加「全部/表情包/漫画」分类（基于自动打标）；侧边栏加「功能配置」入口。
- **T6 自动打标**：表情包/漫画出图成功后按功能自动打标（meme_text/meme_img→「表情包」，comic→「漫画」），复用图库 tags 机制，不动表结构。
- **T7 发布**：新增 `comic.py` 已纳入打包清单；前端重新构建注入版本号。

注：此前已发布的 v5.5.1（日志打印工作流开关）、v5.5.2（自然语言 LoRA 提取）、v5.5.3（多管线 LoRA 自动锚到非 GGUF 主模）均为本期之外的独立修复，保留有效。

## v5.5.3

- **LoRA 自动锚点探测：多模型工作流优先选基础生图主模**：漫画 / boogu-edit 这类「GGUF 编辑模型 + 标准 anima 生图模型」双管线工作流，之前锚点自动探测会取第一条 sampler 的 GGUF 模型（无法叠加标准 LoRA、且不是要改的生图管线），导致 LoRA 形同失效。现在 `_find_injection_anchors` 优先把 LoRA 锚到「非 GGUF」主模，并尽量把 CLIP 锚点对齐到同一条生图管线（用于完整模式 LoRA）。单管线工作流行为不变（无回归）。—— 因此漫画工作流通常**不再需要手填 `lora_anchor`**。
- 配置项 `lora_anchor` 的 hint 补充说明上述自动探测行为。

## v5.5.2

- **修复漫画/表情包路径无法用自然语言指定 LoRA**：`/表情llm`(别名 `/表情包llm`)、`/图生表情llm` 里写「用鲸鱼娘lora」这类自然语言不会被识别，LoRA 名没进 `lora_map`、等于没请求。现在漫画造词的内部 LLM 会对照全局 LoRA 库（名称+别名）从用户自由文本里挑出想用的 LoRA 并自动注入（指令 `--名称` 显式指定的优先级更高）。注：双模型漫画工作流（boogu-edit 编辑 + anima 生图）仍需在对应工作流配置里设 `lora_anchor`（anima 主模节点 ID，如 21）才能把 LoRA 锚到正确的生图管线，否则会自动锚到第一条 sampler 的 GGUF 模型而失效。

## v5.5.1

- **修复「用了 /表情包llm 却提示跳过 LLM 造词」**：表情包/漫画造词此前只认独立配置的 `llm_model`（留空即跳过），现在未单独配置时自动回退到翻译模型（`translate_llm_model` / 当前对话 provider），已能翻译就能自动造词。
- **绘图摘要增强**：摘要日志新增「尺寸」（实际注入的宽×高）；表情包/漫画工作流出图时额外列出各槽位文字（含空位标注），便于确认气泡/底部文字是否注入成功。
- **新增配置开关 `log_workflow_json`（默认关）**：开启后每次出图提交时在插件日志里完整打印提交给 ComfyUI 服务器的工作流 JSON，便于排查服务器端报错与参数注入；WebUI 配置页「出图行为」分组同步新增该开关。

## v5.5.0

- **指令拆分：直填与 LLM 解耦**。原 `/表情包` 同时承担「直填」与「LLM 生成」，容易混淆。现拆为：
  - `/表情 画面::气泡[::底部]`（别名 `表情包`/`漫画`/`comic`）：**直填**，不调 LLM、传入啥填啥、不翻译；用 `::` 分隔各槽位，第 1 段为画面提示词，其后依次对应 `prompt_slots` 槽位变量，未给全的槽位留空（对应节点被清空、不出字）。
  - `/表情llm 想法`（别名 `表情包llm`）：AI 自动生成「Anima 画面提示词 + 气泡/底部文字」，气泡/底部由 LLM 自行决定是否出字、放哪。
  - `/图生表情 画面::气泡[::底部]`（别名 `图生表情包`）：**附图 + 直填**，走带 `image_node` 的漫画工作流。
  - `/图生表情llm 想法`（别名 `图生表情包llm`）：**附图 + AI 生成文字**。
  - 旧名 `/表情包` 作为 `/表情` 的别名保留，不破坏已有习惯。
- **聊天智能体（LLM）路由优化**：即使用户只说「画个表情包/来张漫画」、Agent 误选通用 `comfyui_draw`，插件也会在 `llm_draw` 里检测到表情包/漫画意图（命中关键词），自动重定向到漫画工作流并调用内部 LLM 生成槽位文字，确保出图带气泡/底部文字。`comfyui_draw` 工具描述也已明确：表情包/漫画/带字梗图应改调 `comfyui_comic`。
- **图生表情包工作流智能选择**：`_resolve_comic_wf` 在图生图场景优先挑「同时配置了 `prompt_slots` + `image_node`」的漫画工作流；若 `--wf` 指定的是纯文生图漫画工作流，自动改挑带 `image_node` 的，避免图生图因缺 LoadImage 节点报错。

## v5.4.4

- **修复表情包/漫画槽位未清空工作流预设文字**：此前注入层遇到空值会「跳过」节点，导致工作流 JSON 里固化好的预设文字（如「摸鱼中」「问题不大」）残留。现在「已尝试生成文字」时空值=清空对应节点（写空字符串），彻底清掉预设。
- **修复 LLM 只生成部分槽位（第二个槽位没传）**：内部 LLM 造词（`_comic_build_prompts_llm` / `_comic_write_slots_llm`）现在覆盖所有槽位变量，LLM 未填或返回空记 `""` 交由注入层清空，避免漏填/漏清。
- **气泡/底部文字支持「可选」**：LLM 在 JSON 里对不需要的位置返回空字符串或省略该键，该位置即不出字（节点清空）。LLM 自行决定只出气泡 / 只出底部 / 都出 / 都不出。
- **无模板槽位取值修正**：无模板槽位按变量名（var）而非 slot key 取值，避免 key≠var 时取不到而漏填。
- `comfyui_comic` 工具：无法生成槽位文字时返回 None（沿用工作流默认），生成成功时覆盖全部变量（空=清空）。

## v5.4.3

- **修复 `comfyui_comic` / `/表情包` 误用普通文生图工作流**：`_auto_comic_workflow` 现在严格只在「配置了 prompt_slots 的漫画工作流」范围内解析工作流。显式指定或 `default_comic_workflow` 若填成了普通文生图/图生图工作流，不再静默用它出图，而是回退到自动探测漫画工作流（唯一则直接用）；仅在确实没有任何漫画工作流时才报错。
- `comfyui_workflows` 列表新增「[漫画/带字]」标记（标注配置了 prompt_slots 的工作流），并说明只有这类能用于 `comfyui_comic`；`comfyui_comic` 工具说明也明确「只能传漫画工作流，禁止传普通文生图工作流」。

## v5.4.2

- **`/表情包` 指令也能让 LLM 理解想法并生成完整提示词**：以前指令路径只把用户原话当 anima 提示词、LLM 仅把原话"翻译"成气泡文字（难怪像复述）。现在 `/表情包 一句想法` 会用 LLM 一次性产出「Anima 动漫画面提示词(英文 Danbooru) + 气泡/底部等槽位文字」，气泡文字也更贴合梗、更口语化，而不是照搬原话。
- 新增两个配置开关（默认开）：`enable_llm_prompt`（是否用 LLM 扩写画面提示词）、`enable_llm_slots`（是否用 LLM 生成表情包文字）。
- 指令支持 `--raw` 参数：绕过 LLM 扩写，直接把原话当提示词、并用工作流写死的默认文字（与旧版行为一致，便于自己手写好提示词）。

## v5.4.1

- **`/表情包` 不再强制写 `--wf`**：工作流解析优先级为「显式指定 > 配置 `default_comic_workflow` > 自动探测」。自动探测会优先选配置了 `prompt_slots` 的工作流；若只有一个候选（或全工作流只有一个），直接选用，无需任何参数。多个候选时给出友好提示让你用 `--wf` 指定或配置默认值。聊天调用 `comfyui_comic` 工具同样适用此规则。

## v5.4.0

- **新增表情包 / 漫画功能（功能层）**：在 v5.3.0/5.3.1 的「多槽位提示词注入」底座之上，实现「自然语言直出带字表情包 / 漫画」。新增指令 **`/表情包`**（别名 `漫画` / `comic`）与 LLM 工具 **`comfyui_comic`**：当目标工作流配置了 `prompt_slots` 时，插件会用内置 LLM 按用户原话自动为各槽位生成文字（如气泡台词 `bubble`、底部旁白 `bottom`、多格分镜 `comic`），无需手填，再注入对应节点出图。聊天场景说「来张表情包，用鲸鱼娘，画面是帮用户写代码时偷偷删掉学习资料」即可直出。
- **新增 `default_comic_workflow` 配置项**：`/表情包` 指令与 AI 调用 `comfyui_comic` 未显式指定工作流时默认使用的工作流（留空回退「表情包」）。
- **修复扁平模板三花括号占位符渲染**：用户模板里 `气泡内写着{{{bubble}}}` 这类 `{{{var}}}` 占位符此前走 `str.format` 会被渲染成 `{问题不大}`（带多余花括号）。现渲染器优先支持 comfyui 风格三花括号占位符，并保留单花括号 `{var}` 向后兼容。
- **skill 文档指引**：`skills/comfyui-draw/SKILL.md` 新增 `comfyui_comic` 小节，明确「要带文字的表情包 / 漫画就用 comfyui_comic，且 `prompt` 只传画面描述、不要手填文字槽位」。

## v5.3.1

- **修复 WebUI 里看不到 v5.3.0 新增字段的问题**：Vue 控制台（`WorkflowsView.vue`）的工作流表单是**硬编码**的，不会从 `_conf_schema.json` 动态渲染 —— 后者只作用于 AstrBot 原生配置页。因此 v5.3.0 新增的配置项在 WebUI 里根本不显示。现已在表单补上「宽高注入范围」（下拉：single / all / none）与「多槽位提示词注入」（JSON 文本域，附填写说明）。
- **修复多槽位提示词注入「填了却没生效」的静默失效**：WebUI 文本域保存的是 JSON **字符串**，而后端直接 `for _slot in wf.get("prompt_slots")` 遍历 —— 对字符串遍历会逐字符迭代，随后的 `isinstance(_slot, dict)` 判定全部为 False，槽位被静默跳过且**日志无任何报错**。现后端统一归一化（字符串先 `json.loads`，同时兼容直接写对象数组的配置方式）；WebUI 保存前增加 JSON 合法性校验，格式错误直接拦截提示，不再无声吞掉。

## v5.3.0

- **新增「多槽位提示词注入」（`prompt_slots`），为表情包 / 漫画功能铺路**：此前一条工作流只能注入一处正向 / 负向提示词，无法支持「anima 生图 → boogu 编辑加字」这类**需要多处、语义不同文本**的两阶段工作流。现工作流配置新增 `prompt_slots`（JSON）：每个槽位声明 `key` / `node` / `field` / `vars` / `template`，插件按声明把多段文本分别注入不同节点（如表情包：节点 `15` 走常规正向提示词、节点 `11` 走 boogu 加字指令）。模板支持**分块条件渲染**（变量为空则整块不渲染，避免生成「空气泡」）与**按字数分档自适应**（`tiers`：气泡宽度 / 字号 / 行数随字数自动选择——短文案单行大字、长文案两行并放大气泡）。主正向提示词仍走原有 `positive_node` 全流程（中文翻译 / LoRA 预设 / 触发词追加），不受影响。**留空即完全不启用，现有工作流行为逐字不变。**
- **新增「宽高注入范围」（`resolution_mode`）**：`single`（默认，与旧行为一致，只改 `resolution_node` 或第一个 EmptyLatentImage）/ `all`（改**所有** EmptyLatentImage，供两阶段串联工作流保持前后 latent 尺寸一致，避免构图被拉伸）/ `none`（完全不注入，沿用工作流 JSON 原始尺寸——适合多格拼接等尺寸固定的工作流，也可用来避开 `default_width/height` 的 512 兜底）。
- **新增设计文档** `docs/comic-meme-design.md`：记录表情包 / 漫画功能的需求边界、槽位架构、Boogu-Image-0.1 的能力调研与参考局限、自适应档位表、文案规范，以及「LoRA 锚点误判 / 宽高只改一处 / 512 兜底 / 采样参数一刀切」四个已知坑与对策。

## v5.2.26

- **修复剧情推演「只出一张图就没了」**：单轮出图闸门（`per_run_max_calls`）原本以「用户消息指纹」界定轮次边界。剧情自动推演时 event 始终是用户最初「进入剧情」的那条消息、指纹不变，导致整段推演被算作一轮，出第一张图后闸门关门、后续全被拦截（表现即「一下就没了」）。现改为**按 bot 的消息条数计轮次**——在推演循环每步（bot 的一条推演消息）出图前重置该会话的单轮闸门，使 bot 每推进一步都能继续出图，同时仍保留「单步最多出 `per_run_max_calls` 张」的限制。

## v5.2.25

- **调整无限绘图指令 + 新增白名单**：`/无限发图` 主指令更名为 **`/无限绘图`**（旧名 `无限发图`/ `持续发图`/ `unlimited_draw`/ `连发图` 仍作别名可用）。新增配置 `draw_auto.unlimited_draw_whitelist`（用户 ID 白名单，每行一个或逗号分隔）与 `draw_auto.unlimited_draw_whitelist_admin`（默认关）：默认关时**管理员不受白名单限制、随时可用 /无限绘图**；开启后管理员也须白名单内。普通用户不在白名单则被拒绝（提示「该指令仅白名单用户可用」）。按用户的状态开关仍持久化保留。

## v5.2.24

- **修复「/无限发图」开关动不动自动关的问题（改为持久化）**：此前按用户的无限发图开关只存在内存 set 里，插件一旦被热更新 / 重载 / 重启就会清零，表现为「动不动就自动关」。现改为持久化到插件数据目录的 `unlimited_draw.json`：首次读取从磁盘加载、指令切换时写盘，重启 / 重载后开关仍保留，直到手动 `/无限发图 关`。

## v5.2.23

- **剧情模式新增「最短推演步数」（`story_mode.min_steps`，默认 3）**：进入后至少自动推进这么多步才允许自然收尾/暂停，修复「刚开启就结束」的问题。LLM 中途返回空内容（`[NARRATIVE]` 为空）时不再直接结束，而是自动重试（prompt 明确要求必须写出叙事正文，最多重试 4 次），重试仍失败才提示暂停；同时「单次步数上限」（`auto_steps_per_run`）在未达到最短步数前不生效。设 0 表示不限制。

## v5.2.22

- **修复 llm_draw 后台续画报 NameError（`_remain_prompts` 未定义）**：出图计划的剩余项变量定义处为 `_remain_items`，但触发「后台续画」分支时的判断与提示文本误用了 `_remain_prompts`，LLM 让画多张且单批达到上限（转后台续画）时抛 `NameError: name '_remain_prompts' is not defined`。已统一为 `_remain_items`，后台自动补发剩余张数恢复正常。

## v5.2.21

- **修复 comfyui_draw 工具调用报错**（`TypeError: ComfyUIDrawPlugin._normalize_prompts() got an unexpected keyword argument 'prompt'`）：`@filter.llm_tool(name="comfyui_draw")` 与 `@_safe_llm_tool` 装饰器被错误地挂在辅助函数 `_normalize_prompts`（签名只有 `raw`）上，导致 AStrBot 把这个辅助函数注册成了 LLM 工具 `comfyui_draw`，LLM 调用时按 `prompt`/`prompts`/`count` 等参数传入而签名不匹配、报 TypeError。已将装饰器移回真正的工具函数 `llm_draw`，`comfyui_draw` 工具恢复正常（`comfyui_gallery`/`comfyui_loras`/`comfyui_workflows`/`comfyui_img2img` 不受影响）。

## v5.2.20

- **新增按用户的不限轮次发图开关（聊天指令）**：`/无限发图 开|关`（别名 `/持续发图` / `/unlimited_draw` / `/连发图`）让**当前用户**开启/关闭「不限轮次持续发图」——开启后该用户对话里的 LLM 可连续多次发图、一次多张不截断（不受单轮成功次数与单次张数限制），**其他用户不受影响**；无参数时查看自己的当前状态。全局配置 `draw_auto.unlimited_draw` 保留，两种开关独立叠加。

## v5.2.19

- **新增「不限轮次持续发图」开关（`draw_auto.unlimited_draw`）**：默认关闭。开启后画图工具（`comfyui_draw` / `comfyui_img2img`）不再受「单轮最多成功出图次数」与「单次最多出图张数」限制——LLM 可以在对话里连续多次发图、一次要多张也不再截断，适合剧情推演 / 自动连续配图等需要一直出图的场景。★有刷屏风险，仅在你需要「LLM 自己持续发图」时开启。

## v5.2.18

- **剧情模式改为「现实模式」，并接入 AStrBot 正式消息管道**：①剧情不再当「独立小说引擎」自由编角色——默认把正在对话的两个人（用户=男主、bot=女主）按当前对话语境自然写进故事，自动连续推进+配图（如先聊「我们去游乐园」再发「进入剧情模式」，就自动生成一段两人去游乐园的剧情）；虚构模板 / 多女主 / 无女主保留为可选。②剧情文本与配图改走 `context.send_message` 正式通道发送，并同步写入 AStrBot 会话历史（role=bot），解决私聊下插件直发「其他插件识别不到、不进对话历史」的问题——剧情文字等效 LLM 正式回复，后续对话与其他插件（记忆/人设等）可读取。③移除 bot 人格自动绑定逻辑（默认不依赖人格，仅显式指定女主名时使用）。

## v5.2.17

- **剧情角色默认绑定为对话双方，不再用「机器人」占位**：男主默认 = 用户本人（自动取发送者昵称）；女主默认 = bot 本体——名字与人设自动取 AStrBot 当前默认人格（`context.persona_manager` 的人格名与人格 prompt），让剧情中的女主就是与你对话的那个 bot、带着它的人格性格；若 bot 未配置人格则回落「机器人」，也可用 `partner_name`/`partner_profile` 配置或进入指令（`女主:XXX`）覆盖。多女主（`partner_name` 逗号分隔、`partner_profile` 每行 `名::人设`）与无女主（`no_partner`）模式保持不变。

## v5.2.16

- **剧情角色支持多女主与无女主（默认男主 = 用户、女主 = 机器人本体）**：默认女主即与你对话的机器人本体、男主即用户本人。新增：①**多女主**——`partner_name` 支持逗号分隔多个女主，进入时说 `女主:林晚晴、苏月` 可临时指定多个；`partner_profile` 每行 `名::人设` 为各女主配人设；②**无女主**——新增 `no_partner` 配置，或进入时说「无女主」/「不要女主」/「不谈恋爱」/「纯剧情」临时开启，剧情不设恋爱线、专注主线；③剧情 prompt 按模式动态生成角色设定（无女主 / 多女主 / 单女主），多女主时可发展各自支线并保持人设一致。

## v5.2.15

- **剧情模式角色绑定：主角 = 你，女主 = 机器人（可指定）**：此前剧情引擎按第三人称小说自由发挥、LLM 自编主角，导致「剧情里出来的人都不认识」。修复：①剧情 prompt 注入角色设定——主角即用户本人（第二人称交互视角），女主默认机器人本体；新增配置 `story_mode.user_name`（主角称呼，留空用「你」）/ `partner_name`（女主名字，默认机器人）/ `partner_profile`（女主人设，可空）；②进入指令支持临时指定，如 `进入剧情模式 女主:林晚晴`、`主角:阿明`；③叙事改为第二人称交互式，用户发的消息视为主角的言行/选择，不再另造主角或写路人。

## v5.2.14

- **修复剧情图片关联失败**：main.py 调用 `StoryStore.link_image()` 时传入了其签名不支持的 `user_id` 参数，导致日志报 `[剧情] 关联图片失败: StoryStore.link_image() got an unexpected keyword argument 'user_id'`，剧情期间生成的图片无法关联进档案。已移除多余参数（图片通过 `session_id` 关联，归属用户由会话记录提供），剧情图片关联恢复。

## v5.2.13

- **彻底修复剧情档案接口路由被跳过（真正的根因是死代码缩进）**：v5.2.11 / v5.2.12 误判为模块缓存 / 旧类问题，实际真凶是 `webui_api.py` 中「剧情模式档案」的 5 个接口方法（`story_sessions` / `story_session_detail` / `story_session_update` / `story_session_delete` / `story_stats`）因缩进错误被嵌套进了 `_log_request` 函数体内、位于 `return wrapper` 之后，是**永不执行的死代码**，从未成为 `WebUIApi` 的实例方法——于是 `getattr(api, "story_sessions")` 永远取不到，路由注册被整体跳过（内嵌页剧情档案不可用；独立 WebUI 复用同一 `WebUIApi` 类同样取不到）。修复：把 5 个方法移回 `WebUIApi` 类内（`gallery_backup` 方法之后）。此版本起内嵌注册与独立 WebUI 的剧情档案接口均正常。

## v5.2.12

- **修复独立 WebUI 剧情档案接口不可用（根因与内嵌页同源）**：独立 WebUI 复用的 `WebUIApi` 实例 `self._api` 由 main.py 初始化时用 `import_module` 返回模块的**全局类**重建，在 reload 失败 / `sys.modules` 缓存被污染时拿到的仍是旧类（缺 `story_sessions` / `story_session_*` / `story_stats`），导致独立 WebUI 的 `/story/*` 接口不可用。修复：抽出公共函数 `get_webui_api_class()`（reload 优先 + 从磁盘 `__file__` 强制重新执行源码兜底），内嵌路由注册与 main.py 重建 `_api` 统一复用，确保独立 WebUI 剧情档案接口稳定可用。

## v5.2.11

- **修复 WebUI 剧情档案接口路由被整体跳过（`[WebUI] 跳过未实现路由（WebUIApi 缺少方法）: /story/...`）**：AStrBot 热更新只重载 main.py，`webui_api` 模块可能残留旧版；而 `register_web_api` 原实现 reload 后仍用「函数所在模块的全局名 `WebUIApi`」创建实例——在非标准加载 / `sys.modules` 缓存被污染时，该全局名指向的仍是旧类（缺 `story_sessions` / `story_session_*` / `story_stats`），导致全部剧情档案路由被 `_h` 判为「缺少方法」而跳过（仅内嵌页剧情档案不可用，其余路由正常）。修复：改为从 reload 返回的模块对象上取 `WebUIApi` 类，并增加兜底——reload 失效时从磁盘 `__file__` 强制重新执行模块源码拿最新类，确保剧情路由一定可注册。独立 WebUI 剧情接口同步加方法存在性防御，缺方法时返回友好提示而非报错。

## v5.2.10

- **修复剧情模式自动推演被分支选项卡住、只出一张图就停**：原逻辑 `ask` 默认 True 且 LLM 每步给 `[OPTIONS]` 分支选项时,会 `paused=True` 阻塞等待用户消息,你若不插话就永久卡住(只出了第一步头图那 1 张),违背「自己一路推进」的剧情模式设计。修复:给出选项不再默认阻塞推进(新增 `story_mode.pause_on_options` 开关,默认 false,仅显式开启时才在选项处暂停);`ask_default` 配置项此前被硬编码忽略,现已真正生效;剧情提示词优化为 `[OPTIONS]` 只在关键节点(章节结束/重大抉择)出现,避免自动推进时每步刷选项噪音。修复后 bot 会真正自动一路推进并按 `image_strategy` 连续出图,你随时插话仍可作为新指令改变方向。

## v5.2.9

- **comfyui_draw / comfyui_img2img 支持 prompts 每项独立参数（per-item 多工作流出图）**：`prompts` 数组现兼容「对象数组」写法，每条可独立指定 `{prompt, workflow, img2img_workflow, loras, width, height, denoise, seed}`，未写字段回落全局参数。典型场景「真人、动漫各来一张」可一次调用传 `[{"prompt":"写实美女","workflow":"写实"}, {"prompt":"动漫少女","workflow":"Anima"}]`，两张各用各工作流出齐，不再因被单轮出图闸门拦回而只发一张。旧「纯字符串数组」写法完全兼容（每条共享全局参数）。

## v5.2.8

- **修复剧情档案接口报错（WebUIApi 缺少 story_sessions / story_stats）**：`register_web_api` 在注册路由前自保 `reload` 本模块，确保使用磁盘上最新代码定义的 `WebUIApi` 类（AStrBot 热更新只重载 main.py，依赖模块可能残留旧版）。同时 routes 列表构建改用 `getattr` 安全获取 handler，缺方法时仅跳过该路由而非整体抛 `AttributeError`，避免主控制台全部路由注册失败（否则 schema/config/gallery 等也全挂）。

## v5.2.7

- **剧情配置表单体验优化**：`中间步骤出图策略`(image_strategy)改为中文下拉框（大模型自判 / 固定步数间隔 / 概率随机），不再手填英文值；后端判断同步改为中文值。预设剧情模板(templates)在 WebUI 配置页改为可增删的「模板名 :: 世界观设定」列表编辑器（底层仍为文本，数据格式不变）。

## v5.2.6

- **修复剧情图库模块缺失导致初始化失败**：打包清单 `build_zip.ps1` 的显式文件列表遗漏了 `story_store.py`，导致安装后报 `No module named 'story_store'`、图库功能不可用。已将 `story_store.py` 加入打包清单重新发布。

## v5.2.5

- **剧情中间出图支持三种策略（默认大模型自判）**：`story_mode.image_strategy` 可选 `llm`（默认，由大模型自行判断是否出图，尊重剧情节奏）/ `interval`（按 `image_every` 固定步数间隔出图）/ `probability`（每步按 `image_prob` 概率随机出图）。头图与尾图仍始终必出。新增 `image_prob` 配置（默认 0.4）。

## v5.2.4

- **修复独立 WebUI 剧情档案接口报错**：`standalone_webui` 的 `WebUIApi` 实例在模块 reload 前已用旧类创建，导致独立 WebUI（主力通道）调用 `/story/sessions`、`/story/stats` 报 `AttributeError`。改为 reload 后重建该实例，使用最新类。
- **剧情出图改为四路并存**：头图必出、尾图（整段结束）必出、LLM 在 `[DRAW]` 指定出、并按新增 `image_every`（默认每 3 步）间隔自动出图，不再纯靠 LLM 自觉（解决「不说就不出图」）。
- **剧情提示词强化故事性**：要求每步只推进一个具体场景/动作/对话、具体生动描写、禁止一步速通；LLM 返回空叙事时自然收尾（暂停等你「继续」）。

## v5.2.3

- **修复 v4.27.4 配置 schema 加载失败**：`story_mode.loop_interval_sec` 的 `number` 类型在 AStrBot v4.27.4 不受支持，改为 `float`（支持类型白名单：int/float/bool/string/text/list/file/object/template_list/dict）。

## v5.2.2

- **修复 v4.27.4 加载失败**：剧情模式入口装饰器 `filter.on_message()` 在 AStrBot v4.27.4 已移除，改为 `filter.event_message_type(filter.EventMessageType.ALL, priority=25)`（与既有用户图片捕获钩子同款 API），恢复插件可加载。

## v5.2.1

- **剧情模板内置示例**：`story_mode.templates` 默认值预置 5 个可直接试的模板（末日 / 校园 / 古风 / 星际 / 奇幻），进入时说「进入剧情模式 末日」等即可套用其世界观设定；用户仍可在配置里增删自定义模板（每行 `模板名::世界观/开场设定`）。

## v5.2.0

- **剧情模式升级为主动推演引擎（仅私聊）**：从「被动记录器」改为 bot 进入后自动连续推演——每推进一步先发叙事文本、再按情景配图（头尾必发），关键节点偶尔抛 2-3 个分支选项。由 `main.py` 的 `_story_run_loop` 后台 asyncio 循环驱动，期间不断用 `event.send` 主动发消息、`_do_draw` 底层出图（绕过单轮闸门、并自动关联档案），无需用户每轮催促。新增能力：
  - **进入指令进阶**：触发词后可追加主题（`进入剧情模式 末日废土`）、预设模板名（`templates` 配置 `名::设定`）、续写旧档（`进入剧情模式 续写 12`）、以及「别问 / 你推进」关闭互动选项。
  - **上下文进入**：进入时自动抓取进入前最近 `context_turns` 轮私聊对话当开场背景（默认 10）。
  - **打断与改向**：推演中你发任何消息都交给循环处理——新指令即改变后续走向并开新章（步数重置）；回复选项沿该分支继续；「继续」恢复暂停的推演；「停」结束并生成摘要。
  - **章节制软步数（Z 方案）**：`chapter_steps` 控每章步数（0 = AI 自判章节完整），推满即开新章重计；`auto_steps_per_run` 限制单次连续步数（默认 12，到顶暂停防刷屏）。
  - `_conf_schema.json` 的 `story_mode` 块新增 `context_turns` / `ask_default` / `chapter_steps` / `auto_steps_per_run` / `loop_interval_sec` / `templates` 六个字段。

## v5.1.2

- **修复：生图成功后 LLM 误以为「没出图」而读路径 / 重发**：根因是 `comfyui_draw` / `comfyui_img2img` 成功出图后回传给模型的工具结果只用中性话术（甚至直接说「本次调用没有再产出新图」），既不给图片路径、也没禁止它去读取路径或重发。模型收不到「图已发出」的确切信息，就会去乱造路径喂 `astrobot_file_read_tool`，或用 `pc_send_current_media` 把已经发过的图再发一遍，造成重复刷图。现改为：① 原生 / Agent 调用成功返回时直接给出已发送的本地路径，并明确「已发出，不要再读路径 / 不要重发」；② 伴侣插件调用（source 模式）返回的 JSON 新增 `note` 字段，说明图已生成、请用 `image_paths` 直接发送、勿读路径 / 勿重复发送；③ 续画分支提示补充「勿用 `pc_send_current_media` 重复发送已发的图」；④ 单轮闸门命中提示 `_DRAW_RUN_DONE_HINT` 强化「图已经发到聊天里了，不需要、也不应该再调用任何其它工具去读取图片路径或重复发送」。

## v5.1.1

- **修复：剧情档案「更新 / 删除」接口在内嵌 WebUI 与独立 WebUI 均失效**：根因是两个 POST 接口误用了 `request.body_exists` 属性读取请求体，而 AStrBot 内嵌页的 `request` 与独立通道复用的 `WebUIApi` 适配器（`_AioReqAdapter`）都没有 `body_exists` 属性，访问即抛 `AttributeError`，被 `try/except` 捕获后返回「更新失败 / 删除失败」。已统一改为与现有接口一致的 `await request.json(default={}) or {}`（`webui_api.py` 的 `story_session_update` / `story_session_delete`），内嵌页与独立 WebUI 的编辑、删除恢复可用。

## v5.1.0

- **新增「剧情模式」（被动记录，仅私聊）**：用户在私聊发送「进入剧情模式」即开始一段剧情，期间与 bot 的对话（用户/助手轮次）、生成的图片会被自动归档成「剧情档案」；说「退出 / 停」结束并由 LLM 自动生成摘要（可在配置关闭）。群聊与未授权用户不可用。配套能力：
  - **SQLite 档案库 `story_store.py`**：`story_sessions`/`story_turns`/`story_images` 三表，字段尽量详尽（人、平台、时间、标题、摘要、情绪/基调、场景设定、角色、标签、评分、备注、来源、对话轮次、图片数、消息数等），WebUI 可按关键词/用户/状态/日期范围检索与分页。
  - **配置折叠模块**：`_conf_schema.json` 新增 `story_mode` 块（启用开关、白名单、进入/退出触发词、退出 LLM 摘要开关、自动关联图片开关、本地保留上限），WebUI 配置页独立折叠区「剧情模式」。
  - **WebUI 管理页**：新增「剧情档案」页（`pages/anima-console-vue`），列表 + 概览统计 + 详情抽屉（完整字段 + 对话气泡 + 关联图片缩略图 + 可编辑标题/摘要/标签/评分等 + 单条/批量删除），内嵌页与独立 WebUI 双通道均已接入。
  - **引擎钩子**：`main.py` 新增 `_on_story_message`（`@filter.on_message`，仅私聊、白名单闸、进入/退出/记录）与 `_on_story_llm_response`（捕获 bot 回复落库），出图成功处自动关联图片到进行中的剧情档案。

## v5.0.14

- **修复「指令能出图、但 LLM 自然语言出图提示无权限」的不对称**：根因是白名单启用时，LLM 工具回调事件上的 `get_group_id()` 在某些平台/版本下返回空（原 `_check_blacklist` 注释声称「不存在则从 session_id 兜底」但代码并未实现该兜底），导致「按群」的白名单/黑名单在工具路径下命中不到，而 `_do_draw` 指令路径的同一事件群号正常——于是 `/draw` 能出、LLM 调 `comfyui_draw` 却被判无权限。现新增统一的 `_event_ids(event)` 提取（优先 `get_sender_id()`/`get_group_id()`，缺失时从 `session_id` 兜底解析群号/用户号，仍为空再退用 `_last_event` 真实会话事件），`_check_whitelist` 与 `_check_blacklist` 均改用它，使指令与工具两条路径的权限判定完全一致。另在 LLM 工具权限判断前加诊断日志（`【绘图·工具权限】user=... group=... whitelist_active=...`），便于核对解析到的身份是否与白名单/黑名单配置匹配。

## v5.0.13

- **修正 WebUI 配置页「权限与图库」模块顺序**：v5.0.12 的更新日志称已将发图白名单与绘图黑名单调整为相邻，但 WebUI 配置页（`webui-src/src/views/ConfigView.vue` 的 `GROUP_META` `keys` 数组）实际并未修改，生图次数限制 `draw_limit` 仍夹在白名单与黑名单中间。现已在源码真正把顺序改为 `allow_draw_users → blacklist → draw_limit → gallery` 并重新构建 WebUI（`pages/anima-console-vue`），白名单与黑名单在配置页中相邻摆放。白名单「启用开关 + 用户/群」结构（v5.0.12 已写入 `_conf_schema.json`）随之在 WebUI 中正常显示。

## v5.0.12

- **发图白名单 `allow_draw_users` 升级为「启用开关 + 用户/群」结构**：原纯文本框（仅能填用户 ID）改为对象，新增 `enabled` 总开关与 `groups` 群组字段，与绘图黑名单 `blacklist` 结构对齐（白名单同样支持按群 / 按人）。白名单优先、与黑名单互斥的语义不变：白名单启用且列表非空时只看白名单，未命中即拒绝且跳过黑名单；白名单关闭或为空时走黑名单。代码侧 `_do_draw` 入口与 `comfyui_draw` 工具入口的权限闸门外提为统一的 `_check_whitelist` / `_is_whitelist_active`。

## v5.0.11

- **修复：绘图黑名单命中时 LLM 反复重试刷出多条消息**：此前 LLM 通过 `comfyui_draw` 触发绘图、而该用户/群已被绘图黑名单拦截时，工具底层把拦截误当成「生图失败」返回给模型（且记了一次后端失败），模型误判为后端故障就反复重试 `comfyui_draw`，每次都生成一条回复 + 语音，实测连刷 3 条。现改为在工具入口（单轮闸门之前）显式做黑名单检查：命中即返回明确的「权限拦截、禁止重试」文本，模型如实告诉用户「你暂无绘图权限」、不再重试，也不会再记失败次数。白名单优先判定与 `_do_draw` 一致；伴侣插件（带 source）仍走原 `_do_draw` 路径，不受影响。`/draw` 指令路径的黑名单提示不变。

## v5.0.10

- **绘图黑名单 / 白名单拒绝话术统一为「你暂无绘图权限～」**：此前黑名单拒绝会直接暴露「你已被加入绘图黑名单」字样，现统一为中性话术，不泄露黑名单 / 白名单机制；/萌绘 分享功能的白名单拒绝也一并改为「你暂无权限使用 /萌绘 分享功能～」。
- **黑名单与白名单改为「白名单优先」互斥**：allow_draw_users 非空时直接跳过黑名单检查（白名单已是最终允许集，黑名单冗余），避免两者同时配置时语义冲突；`_conf_schema.json` 中 `blacklist` 与 `allow_draw_users` 两处 hint 已注明「请勿同时启用、白名单优先」。
- **优化单轮闸门拦截提示 `_DRAW_RUN_DONE_HINT` 措辞**：明确「是这条消息已经出过图、不是系统限制一轮只能一张」，降低 LLM 把它误读成「限制一张」并自作主张「换个话题」的概率（该提示是传给模型的工具结果，模型据此自由生成自然语言回复）。

## v5.0.9

- **修复：独立 WebUI 限额页「保存全局」无效、刷新恢复默认**：根因是独立 WebUI（`standalone_webui.py`）的 `/quota/save_global` 接口只是占位 stub（直接返回提示、未写入配置），前端保存时收到成功却什么都没存。现已实现真正写入插件 config 的 `draw_limit` 并 `save_config()`（与配置页 `/config` POST 同一写法），重启插件后限额页保存的全局限额可正常持久化。AStrBot 内嵌页的 `quota_save_global` 原本已正确实现，本次无需改动。

## v5.0.8

- **修复：WebUI 生图限额页点击「配置 / 重置」报错 `ReferenceError: dialog is not defined`**：根因是 `webui-src/src/views/QuotaView.vue` 的 `<script setup>` 调用了 `dialog.info()` / `dialog.warning()` 却漏掉 `useDialog` 的导入与 `const dialog = useDialog()` 声明（其余 view 均已正确引入）。已补上导入与声明并重新构建 WebUI，限额编辑与重置确认对话框恢复正常。

## v5.0.7

- **根治「超时后卡死十几分钟不回消息」**：根因是 AstrBot 框架 120 秒工具超时取消了正在 `await event.send`（发 QQ 图）的协程，把 aiocqhttp 的 bot WebSocket 连接打断成半死状态，导致之后所有发图永久挂起（实测日志里超时取消后重试、后续发图卡了十几分钟才靠用户主动发消息触发重连恢复）。现改为**分批 + 后台续画**：单次工具调用最多连续出 `draw_auto.max_images_per_batch`（默认 4）张，并受 100 秒硬性时间兜底约束，确保单批总耗时 < 框架超时、工具能正常 `return`——框架绝不取消我们，发图连接永不坏，绝不卡死。
- **新增 `draw_auto.max_images_per_batch`（默认 4）**：单批生成张数上限（防超时卡死专用）。想要 6 张 / 9 张 / 更多张时**保持默认 4 即可**，插件自动分批——前 4 张立即发、剩余张数转入独立的「后台续画」任务继续生成并自动推送，一次消息即可收齐全部 N 张。中途某张失败只跳过该张，绝不卡死事件循环。★请勿调太大（≥6 在慢服务器上可能逼近/超过框架超时而触发取消卡死）。
- **后台续画（替代旧的手动续画）**：超出单批上限的剩余张数不再要求「用户发消息续画」，而是由工具返回后立即 spawn 独立后台任务补生成并推送，一次消息收齐、不依赖模型是否听话续调、也不会重复出图。模型若仍续调会被单轮闸门拦回（避免和后台任务重复）。
- **单张等待超时硬上限 100 秒**：ComfyUI 队列等待（`wait_for_result`）上限从「可累加至很大」收紧为 ≤100 秒，确保 ComfyUI 层先于框架超时返回错误，工具正常 return，不被框架取消。
- **`draw_auto.per_draw_time_budget_sec` 语义调整**：保留为可选的「更紧时间预算」（>0 时在 100 秒硬兜底基础上进一步收紧）；默认 0 表示不额外限制，完全由 `max_images_per_batch` 张数把关（推荐保持 0）。

## v5.0.6

- **修复超时取消导致「重复出图 / 卡死」**：此前「本轮已出图」的闸门标记写在整次工具调用成功返回之后；一旦工具被 AstrBot 框架的 120 秒工具超时硬取消（CancelledError），标记没提交，模型误以为失败又调用一次、因闸门未关门而重复出图（实测一次要 6 张、结果收到 7 张并卡住好几分钟）。现改为**每张图生成成功即标记**，超时取消后模型重调会被单轮闸门直接拦回，不再重复出图、不再卡死。
- **新增出图软耗时预算 `draw_auto.per_draw_time_budget_sec`（默认 0）**：一次调用串行出 N 张总耗时 ≈ N × 单张（实测约 20~25 秒），6 张约 150 秒、会超过框架默认 120 秒超时。配置一个比框架超时要小的值（如 100）后，插件会在预算用尽时主动停下剩余张数，并提示「还差几张、请发任意消息我继续画」（新消息开启新一轮、可续画完），避免被框架硬超时在半途砍断、最后几张丢失。默认 0 表示不主动截断，完全交由框架超时兜底。
- **文档 / 技能同步**：docstring 与 SKILL.md 都加「耗时提示」——出 N 张总耗时较长，请务必把 AstrBot「工具调用超时」调到 ≥ 张数×30 秒（建议直接设 300，可覆盖约 9 张），否则多张会被截断。

## v5.0.5

- **数量逻辑重构：张数 = prompts 的条数，count 恒为 1（预留参数）**：此前 `count` 在传了 prompts 时表示"总张数、平摊到各条"，语义绕且易错；现改为最直观的模型——每条 `prompts` 各出 1 张，张数完全由条数决定，`count` 退为预留字段（将来用于"同一条提示词跑不同种子出多张"），当前一律按 1 处理、一般无需传。
  - "来 3 张猫" → prompts 传 3 条不同画面（每条 1 张）
  - "白天、晚上、深夜各来 2 张" → prompts 传 6 条（白天2+晚上2+深夜2），每条 1 张
- **新增拦截：要 N 张却只用「单条 prompt + count=N」时拦回并教正确写法**：那种写法只会出同一画面的 N 个近似副本，不是用户要的 N 张不同的图。插件直接返回提示要求改用 prompts 数组（只拦一次，第二次放行兜底，避免与模型僵持）。
- **docstring / SKILL.md 同步新规则**：工具说明开头加三条铁律（一次调用、prompts 写 N 条、count 恒为 1），数量表格与示例全部改为新模型；count 标注为"预留，一般不用传"。

## v5.0.4

- **修复：生图画不出来时，模型擅自去图库翻旧图发给用户冒充新图**：用户要的是新画的图，生图失败/被拦回后模型为满足"给图"的诉求，会转去调 `comfyui_gallery` 抓几张不相干的库存旧图发出去，最后跟用户说"发过去的都是之前的库存"。这比直接说失败更让人困惑。现从三层堵住：①插件硬约束——本轮生图失败过或被闸门拦过时，`comfyui_gallery` 的 send 直接拒绝发图并提示如实告知用户；②拦截/失败文案明确写出"不要用图库旧图顶替"；③`comfyui_gallery` 文档与技能文档补上这条禁令。用户本来就想要旧图时不会先去生图，此时计数为 0，不受影响。

## v5.0.3

- **修复：本轮出过图后模型重复调用会空转不停（不出图但一直烧 token）**：单轮闸门拦回时**不计数**，模型换个 seed 就能一直调、一直被拦。实测日志里连调了 **17 次、空转 51 秒**才停，一张新图都没出，用户却要干等。现在拦回时也记一次「重复调用」，超过容忍次数（复用 `max_retry_per_run`，默认 1）后直接返回明确的终止信号，让模型停止调用。
- **修复：`comfyui_gallery` 的 list 列表全是 `gen`，模型认不出图、只能盲发旧图**：列表原本只显示 `source` 字段（值恒为 `gen` / `ref` / `user` 之一），20 条记录显示出来就是一串毫无区分度的 `1. gen` `2. gen`……模型无法判断哪张是哪张，只能按编号盲发，用户于是收到不相干的旧图。现改为显示**提示词摘要（截断 40 字）+ 时间**，例如 `3. 1girl, solo, black_long_hair… [08-31 03:03]`。

## v5.0.2

- **修复（关键）：只传 `prompts` 数组、不传 `prompt` 时被误判成「空参数」并报错退回**：v5.0.0 加的空参数检查只判断了 `prompt` 单条，没看 `prompts` 数组。实测中模型完全正确地一次性传了 6 条 `prompts`，却被插件当成空参数拒绝、要求"把描述填进 prompt 再调一次"——白白浪费一次调用不说，还把模型逼得改成分 3 次调用，而单轮闸门只放行第 1 次，用户最终只拿到 2 张。现在 `prompt` 与 `prompts` 任一非空即视为有画面描述。
- **调整：`prompts` 与 `count` 同时传时，`count` 改为「本次总共出几张」**：原先是「每条提示词各出 count 张」（乘法），但实测模型是把 `count` 当总张数传的——例如传 6 条 `prompts` + `count=6`，本意是"就要 6 张"，旧算法却算出 6×6=36 张。现改为总张数语义、由插件平均摊到各条（3 条 + `count=6` → 每条 2 张；6 条 + `count=6` → 每条 1 张）。不传 `prompts` 时 `count` 仍是"这一个画面出几张"，行为不变。
- **优化：拦截文案写出原因**：改为「同一条用户消息里已经出过图了，本次调用没有产生新的图片（要继续画需要等用户发下一条新消息）」。旧文案只说"没有产生新的图片"不说为什么，模型会自己脑补原因（实测编出过"插件检测到 prompt 相似、复用了缓存""六张之前已经发过啦"），给用户错误解释。
- 技能文档 `SKILL.md` 与 `comfyui_draw` / `comfyui_img2img` 的工具文档同步更新为总张数语义。

## v5.0.1

- **修复（重要）：技能文档 `skills/comfyui-draw/SKILL.md` 没跟上 v5.0.0，还在教模型「分多次调用」**：其中的示例「画三张不同姿势的 → 按 3 次调用」与 v5.0.0 的单轮闸门直接冲突，导致模型把一次请求拆成多次调用（第一次出图、后面几次全被闸门拦回，一张新图都没出）；且该文档完全没有 v5.0.0 新增的 `prompts` 参数，模型因此根本不会用它。现已全面重写数量规则：明确「一条用户请求只调用一次」、`count` 与 `prompts` 的分工、以及下面的乘法语义。
- **新增：「各来 X 张 / 每个 X 张」的明确规则**：总张数 = 画面组数 × X——把每个分组写成 `prompts` 的一项，再把 X 填进 `count`（如「白天、晚上、深夜各来两张」→ `prompts` 传 3 条 + `count=2` = 6 张）。此前规则缺失，模型会把「各来两张」退化成 `count=3`、只出一个画面的 3 张，既数量不对、画面也没分组。`comfyui_draw` / `comfyui_img2img` 的工具文档与技能文档均已补齐，并明确写出「只传 count=X 是错的」。
- **优化：拦截文案明确写出「本次调用没有产生新的图片」**：此前拦截返回给模型的话术与成功收尾几乎一样，模型被拦回却以为自己又成功出了一次图，于是自述「调用了 3 次、每次 count=3、出了 9 张」，而实际只有第一次出了图、用户只收到 3 张。现改为中性陈述事实（依旧不提上限/禁止/闸门），让模型清楚这次没有新图产生。

## v5.0.0

本次为「AI 对话出图停不下来」的**设计重构**：不再猜测模型意图，改为结构性保证。

- **重构（核心）：单轮出图闸门不再猜意图，只看计数**：此前用来防连发的三道防线（「4 秒内重复调用」、30 秒「同参去重」、90 秒窗口出图预算）本质上都在判断「模型是不是在重复调用」，而模型换个参数、或隔十几秒（一张图的正常耗时）再调就能全部绕过。现改为：同一条用户消息引发的一轮 agent run 内，**成功出图次数**与**失败次数**分别封顶，达到上限后本轮再也出不了图——与模型传什么参数、隔多久再调完全无关，不存在绕过的可能。
- **「一次对话出完就停」成为默认**：配置项 `draw_auto.per_run_max_calls` 默认值由 `2` 改为 **`1`**，即一条用户消息最多成功出图一次，出完即关门，等用户下一条新消息才继续。
- **新增：失败重试额度**（`draw_auto.max_retry_per_run`，默认 `1`）：ComfyUI 偶发报错（队列满 / 工作流报错）不会废掉用户整轮对话，允许失败后重试 1 次；同时防「失败→重试→失败」空转。设 `-1` 表示失败不封顶。
- **新增：失败类别可配**：`fail_count_empty_prompt`（空参数调用是否计入失败，默认开）、`fail_count_backend`（ComfyUI 后端失败是否计入，默认开）。不想让某类失败占用重试额度可单独关掉。
- **修复（关键）：空参数 `{}` 不再兜底提取对话文本当提示词**：此前模型画完又用空参数调用时，插件会「好心」从对话历史里抓文本当 prompt 再画一张，把上一轮的指令/系统提示当成画面描述，陷入「成功→收尾→空参→兜底又画」的死循环。现在**不带 source 的直调一律直接报错**，要求模型把画面描述填进 `prompt` 后再调一次（配合上面的失败重试额度生效）；伴侣插件等**带 source 的第三方调用保留原有兜底链路**，不破坏既有集成。
- **新增：一次画多个不同画面（`prompts` 数组参数）**：`comfyui_draw` / `comfyui_img2img` 新增 `prompts` 参数，支持「分别画猫、狗和兔子」这类需求一次传完（每项一个画面），配合 `count` 可表示每条各出 N 张。从此不需要为了多画面把一次请求拆成多次调用（拆开也会被闸门拦回）。
- **调整：单次出图张数上限改为「按单次调用」截断**：`draw_auto.max` 不再统计 90 秒窗口内的跨轮累计，只看这一次调用要出几张——无论 `count` 填多少、`prompts` 传几条，总张数超出上限即截断（上限 9、要 10 张 → 只出 9 张），并返回一句中性的事实说明、由模型自行告诉用户。
- **清理：删除已失效的旧防线**：移除「4 秒内重复调用」拦截、30 秒「同参去重」、90 秒窗口出图预算，以及随之废弃的 `draw_auto.window`、`draw_auto.admin_exempt` 两个配置项（旧配置残留无害，插件不再读取）。限制现在统一为「单轮成功次数 + 单次张数上限 + 小时/天限额」，对包括管理员在内的所有人生效。
- **优化：收尾文案不再堆警告**：拦截与成功收尾返回给模型的文本改为中性自然（「图片已经生成并发送给用户了。请用一句话简短、自然地收尾即可。」），不再堆「绝对不要 / 禁止 / 上限」之类的警告——事实证明这类提示对模型没用，只会白烧 token。防循环完全交给结构性闸门保证。

## v4.9.97

- **补丁（针对 v4.9.96 仍未堵住的死循环入口）：空参数 `{}` 收尾后重复调用**：日志复现的真实死循环是——首次出图成功并收到「收尾指令」后，模型 10 秒后又用**空参数 `{}`** 调 `comfyui_draw`，插件原先会「好心」从对话里兜底提取文本当 prompt 再画一张，于是把历史对话内容（如 "Describe the scene by yourself..."）反复当提示词，陷入「成功→收尾→空参再调→兜底又画」的无限循环。v4.9.96 的次数闸门最多能拦到第 3 次、仍会多画 1 张。
- **新增：本轮已出图 + 空参数 → 直接收尾拦截**：`comfyui_draw` / `comfyui_img2img` 在 prompt 兜底提取之前，若检测到「本轮 agent run 内已经成功出过图」且「本次 prompt 为空」，一律直接返回硬收尾提示、**不再兜底提取对话文本去生图**。首轮空参数（本轮还没出过图）仍走正常兜底，不误伤纯自然语言触发的正常画图。该拦截不受 `admin_exempt` 影响，伴侣插件 source 调用豁免。
- **强化返回文本**：明确告诉模型「这次空参数说明你不需要再画，不是想再画一张」，从源头减少模型误以为收尾后还要补调用的行为。

## v4.9.96

- **修复（重要）：图都发完了模型还在一直画、停不下来**：根因是原有的三道防连发防线在真实场景下全部失效——①「4 秒内重复调用」拦截：一张图要画十几秒到几十秒，两次调用间隔必然 > 4 秒，形同虚设；②会话出图预算：`draw_auto.admin_exempt` 默认开启，管理员直接豁免、完全不计数；③「同参去重」只在 `comfyui_img2img` 里写了（窗口还只有 30 秒），`comfyui_draw` 根本没实现。而 AstrBot 侧那条 `[SYSTEM NOTICE] ... executed the same tool N times` 只是给模型的软提示，不会强制终止工具循环，于是模型每调一次插件就真出一张图。
- **新增：单轮请求出图闸门（本次主修复）**：按「同一条用户消息引发的一轮 agent run」硬性封顶——①成功出图次数达到上限后一律拦截；②同一轮内用完全相同的参数重复调用一律拦截（参数指纹含 prompt/负向/工作流/宽高/seed/count/denoise/参考图/LoRA）。轮次边界取触发本轮 run 的用户消息指纹，用户发新消息自动重置，`on_agent_done` 时也会清除，不影响下一条消息继续画。该闸门**不受 `admin_exempt` 影响**，对包括管理员在内的所有人生效；伴侣插件主动调用（带 source）仍豁免。
- **新增：配置项「单轮最多出图次数」（`draw_auto.per_run_max_calls`，默认 2）**：同一条用户消息里画图工具最多成功出图几次（超出即拦截并让模型收尾）；设 0 表示只做同参去重、不限次数。要 3 张以上请让模型一次传 `count=N`，而不是分多次调用。
- **优化：工具说明里补上「一条请求只调一次」的硬约束**：`comfyui_draw` / `comfyui_img2img` 的文档新增明确条款——要 N 张就在一次调用里传 `count=N`，禁止在同一条请求里反复调用（换参数再画也不行，闸门会直接拦掉）。从源头减少模型循环调用。

## v4.9.95

- **新增：已读回执表情支持直接填 emoji 字符**：此前 `emoji_id` 会被强制转成整数，导致配置里填 `👀` 这类 emoji 字符时转换失败、根本贴不出表情。现 `draw_ack_emoji_id` 两种填法都支持——①纯数字 = QQ 表情编号（如 `289`，自动走 `emoji_type=1`）；②emoji 字符（如 `👀`，自动走 `emoji_type=2`）。默认仍是 `289`。
- **新增：`draw_ack_emoji_type` 支持 `auto`（默认值）**：按上一项自动判定类型（数字编号用 `1`，emoji 字符用 `2`）；仍可手动填 `1` / `2` 强制指定。
- **优化：排障指令 `/绘图表情` 同步支持 emoji 字符**：可 `/绘图表情 289` 试编号，也可 `/绘图表情 👀` 直接试 emoji 效果。

## v4.9.94

- **修复：QQ 表情回应调用与参考实现并不一致**：此前与 `astrbot_plugin_parser` 的 `EmojiLikeArbiter` 存在三处差异——走 `bot.call_action(...)` 而非 `bot.set_msg_emoji_like(...)`、`emoji_id` 传字符串而非整数、群聊时额外多传了 `group_id`。现抽出统一的 `_set_msg_emoji_like()`，调用参数与参考实现逐项一致（仅 `message_id` / `emoji_id(int)` / `emoji_type` / `set`）。
- **新增：排障指令 `/绘图表情 <编号> [类型]`**：对当前这条消息贴指定编号的表情回应，用来快速确认「某个编号对应哪个表情」。例如 `/绘图表情 289`（类型默认 1 = QQ 经典表情）。该指令自身不会再叠加已读回执，避免干扰判断。
- **说明**：默认回执表情 `emoji_id=289` 沿用的是参考插件仲裁机制所用的表情，它本身就是个「眼睛」类表情。想换成别的表情（如睁眼），用 `/绘图表情 <编号>` 试出目标编号后填进 `draw_ack_emoji_id` 即可。

## v4.9.93

- **调整：QQ 已读回执默认表情与 `astrbot_plugin_parser` 仲裁机制保持一致**：默认 `emoji_id` 由 `124` 改为 `289`（即 parser 插件仲裁时贴出的那个表情，已在 aiocqhttp + LLOneBot 环境验证可稳定贴上）。想换其它表情直接改 `draw_ack_emoji_id` 即可。

## v4.9.92

- **修复：QQ 已读回执贴错表情（关键修复）**：`set_msg_emoji_like` 缺少 `emoji_type` 参数。部分 OneBot 实现（LLOneBot）在缺少该参数时会按 `emoji_id` 字符串长度猜测表情类型（`emojiId.length > 3 ? '2' : '1'`），此前默认的 `128064` 长度 6 被判成 type `"2"`，于是贴出了错误的表情。现显式传入 `emoji_type`（默认 `"1"` = QQ 经典表情，配 1~3 位编号），默认 `emoji_id` 改为 `124`（反馈/确认类表情）。协议用法参考 `astrbot_plugin_parser` 的 `EmojiLikeArbiter`（其仲裁表情 `emoji_id=289`、反馈表情 `emoji_id=124`，均为 `emoji_type="1"`）。
- **新增：配置项「QQ 已读回执表情类型」（`draw_ack_emoji_type`）**：表情回应 API 的 `emoji_type`，默认 `1`（QQ 经典表情）。想贴 Unicode 表情类时改为 `2`。

## v4.9.91

- **新增：图库大图详情展示「群名」**：`images` 表新增 `group_name` 列（旧库启动时自动 ALTER 补列），出图归档时通过 AstrBot 的 `event.get_group()` 查询并写入群名，详情面板在「群号」下方新增一行「群名」（取不到时自动隐藏）。群名需要异步查询平台群信息（aiocqhttp 走 `get_group_info`），已加 3 秒超时保护，查询失败或超时一律留空，**不会中断归档与出图**。注：与群号一样，只有新归档的图才有群名，历史图不会追溯填充。

## v4.9.90

- **修复：QQ 表情回应缺少 `set` 参数**：按 NapCat 参考 `set_msg_emoji_like` 接口定义补齐 `set: true`（此前只传了 `message_id` 与 `emoji_id`）。
- **优化：贴表情后记录实际使用的 `emoji_id`**：回执贴成功后以 info 级输出 `【绘图·已读】 已贴表情回应: emoji_id=... message_id=... group_id=...`，便于核对到底贴了哪个表情。注意 QQ 的 `emoji_id` 是内部表情 ID 体系而非 Unicode 码点，因此填 `128064` 并不会贴出 👀，需要填目标表情在 QQ 内的真实 ID（可在插件配置 `draw_ack_emoji_id` 中指定）。

## v4.9.89

- **修复：QQ 已读回执「贴表情」实际是发了一条表情消息**：根因是 AstrBot 的 `AstrMessageEvent.react()` 默认实现就是「发送一条包含该表情的消息」（`astr_message_event.py`），而重写该方法的平台只有 Telegram / Lark / Discord，**aiocqhttp（QQ）并未重写**，于是回执变成往聊天里发一条 👀，而不是在原消息下方贴表情。现对已读回执做统一处理：QQ/OneBot 平台改调 OneBot 扩展 API `set_msg_emoji_like`（Lagrange / NapCat 等实现支持）做真正的原生表情回应；该 API 不可用时只记日志并跳过，**不再退化成发送表情消息**。其余平台仍走 AstrBot 的 `react()`（它们已是原生回应）。影响范围：指令触发与 AI 对话触发（`comfyui_draw` / `comfyui_img2img`）三处回执。
- **新增：配置项「QQ 已读回执表情 ID」（`draw_ack_emoji_id`）**：指定 QQ 表情回应要贴的 `emoji_id`，默认 `128064`（👀 眼睛的 Unicode 码点）。若你的 OneBot 实现表情 ID 体系不同，可在插件配置里调整。

## v4.9.88

- **修复：出图记录页点击缩略图报错 `ReferenceError: records is not defined`**：`LogsView.vue` 的 `viewerImages` computed 里引用了并不存在的变量 `records`，而出图记录的实际响应式变量是 `recRows`，导致该 computed 每次求值即抛异常。
- **修复：出图记录页点击缩略图报错 `TypeError: Cannot read properties of undefined (reading 'findIndex')`**：这是上一条的次生错误——Vue 的 computed 在 getter 抛异常时会先把 `_dirty` 置为 `false`，异常抛出后 `_value` 仍为 `undefined`，之后点击缩略图触发 `openViewer` 再访问 `viewerImages.value` 时因 `_dirty=false` 直接返回 `undefined`，于是 `undefined.findIndex(...)` 崩溃。修好 `records` 后本项错误随之消失，并额外给 `findIndex` 加了空值兜底。
- **修复：多张出图时第 2 张起的种子被固定成 1、2、3**：`llm_draw` / `llm_img2img` 对多张图的种子递增写成 `(seed or 0) + _i`，当调用方**未指定** seed（默认 0）时会算出 1、2、3，再经 `_seed or None` 传参后被当作真实种子固定使用，于是图库里出现种子为 1、2 的图（本应是随机大数）。现改为仅在调用方明确指定 seed 时才递增，未指定时保持随机。
- **新增：图库大图详情展示「群号」**：`images` 表新增 `group_id` 列（旧库启动时自动 ALTER 补列，无需手工迁移），出图归档时从事件写入所属群号，详情面板在「用户ID」下方新增一行「群号」（私聊或取不到群号时自动隐藏）。注：v4.9.86 的群号是分享端从 `session_id` 解析出来的展示值，本次是真实入库的 `group_id` 字段。

## v4.9.87

- **新增：指令「已读回执」**：收到本插件任意指令时，先给那条消息贴一个表情（默认 👀）表示「已读、在处理」，再执行指令。覆盖范围是从 AstrBot handler 注册表**动态收集**的本插件全部触发条件：所有 `@filter.command` 指令及其别名（含中文，如 `/绘图统计` `/绘图排行` `/绘图状态` `/图库` `/萌绘` `/图生图` `/绘图帮助`），以及 `@filter.regex` 正则指令（`/画` `/绘图` `/绘画` `/生图` `/画图` `/作画` `/画画`，与 AstrBot 一致、不受唤醒前缀制约）。以后新增或改名指令自动纳入，不再需要逐个 handler 补回执代码，也不会再漏掉中文指令。可用 `draw_ack_enabled` 开关、`draw_ack_emoji` 自定义表情；贴表情失败不影响指令正常执行。
- **新增：AI 对话触发生图的已读回执**：LLM 工具 `comfyui_draw` / `comfyui_img2img`（自然语言「画一只猫」「把这张图转动漫」）被调用时同样贴表情；伴侣插件等第三方带 `source` 的主动调用会跳过，避免给内部消息误贴表情。

## v4.9.86

- **新增：分享端大图信息栏展示「群号」**：大图底部抽屉信息栏新增一行会话来源，从后端已返回的 `session_id` 解析——群聊显示 `群号 <群号>`（OneBot 群聊 `session_id` 含 `Group_` 前缀等），私聊显示 `会话 私聊`，其他含数字前缀的适配器显示 `会话 <号>`；无 `session_id` 时该行自动隐藏。

## v4.9.85

- **修复：分享端/对话里「把 XX 发我」刷屏「没找到这张图」**：根因是 `comfyui_gallery(mode="send")` 会把 LLM 传来的标签（如「小叽睡裙」）当成 sha256 前缀去查，必然查不到 → 工具反复失败 → LLM 误判未完成任务而重试，每次重试又触发 `_gallery_send_image` 直接 `event.send("没找到这张图，可能已被清理或从未入库。")`，于是刷屏；偶发命中其他图才发出一张。现给 `send` 模式加语义召回兜底：当目标全是非编号、非 sha 前缀的语义词时，自动按 `recall_by_tag` / `search` 召回后发最相关一张，不再把标签当 sha 硬查。

## v4.9.84

- **修复：分享端信息抽屉内点击（点赞/收藏/操作按钮）误收起抽屉**：真正的根因是 `.vdrawer` 上的 `@pointerup="onDrawerEnd"` 在 `dragging` 成立后无条件按方向落位，导致抽屉内任意「纯点击」（无拖动）被误判为收起手势。现改为只有发生过实际拖动（`dragMoved`）才落位，纯点击不改变抽屉状态（握把点击由 `onGripTap` 处理，按钮点击由各自 `@click` 处理）。注：v4.9.83 仅修复了「点图片周围空白误关查看器」，抽屉内点击误收起的问题本次才真正解决。

## v4.9.83

- **修复：分享端图片查看器「点抽屉内也收起」**：原先 `.vfull` / `.viewer-stage` 上的 `@click.self="onVfullClick"` 在点击查看器内部空白时会直接 `closeViewer()`，导致点查看器内部（图片周围区域）也收起查看器。现移除该关闭分支，查看器关闭统一由遮罩点击（`mask-closable`）处理；底部信息抽屉展开时「点大图空白先收起抽屉」的手势仍保留。

## v4.9.82

- **修复：分享端 / 图库列表因 `sqlite3.Row` 无 `.get()` 报错**：v4.9.81 新增的 `_size_of` 用 `row.get("size_bytes")` 取列值，但 `_row_to_dict` 传入的是 `sqlite3.Row` 对象（`sqlite3.Row` 仅支持下标访问与 `.keys()`，没有 `dict.get()`），导致分享站世界/图库/收藏/回收站等列表接口抛出 `Row object has no attribute 'get'` 而整页失败。现改为 try 下标访问 + `KeyError/IndexError` 兜底，对 `sqlite3.Row` 与 `dict` 两种类型均兼容。

## v4.9.81

- **修复：历史老图文件大小显示「—」**：`size_bytes` 列是后加的，迁移只加列不回填，导致建库前生成的图该列为 NULL。现序列化时若该列为空，按磁盘真实图片文件（`_path_of_row`）补算字节数返回；文件已被 LRU 清理（不存在）才回退 0（前端显示「—」）。新图仍由生成完成时 `os.path.getsize` 直接写入。

## v4.9.80

- **切图加载态**：切换上一张/下一张（以及打开大图）时显示「加载中…」动画；`viewerLoading` 在 `setThumb` 时置 true，图片 `onload` 后由 `onViewerLoad` 关闭。切换行为为「切走即停旧加载、直接加载下一张」（浏览器在 `src` 变化时自动取消上一请求），不阻塞切换。
- **「查看原图」按钮内联显示大小**：由 `查看原图(3.2M)` 形式展示原图存储大小（紧凑格式 MB/K），去掉原先会被遮挡的独立标签。
- **抽屉信息区显示文件大小**：在「尺寸」下方新增「文件大小」一行，展示完整格式（如 `3.2 MB`）。

## v4.9.79

- **修复：点击抽屉外部（图片/空白）自动收起抽屉**：上版在滑动手势里误用 `setPointerCapture`，吞掉了随后的 `click`，导致空白点击无法收起抽屉。已移除该捕获，点击外部/图片恢复收起；同时给空白点击加了滑动防抖，横向滑动切图不会被误判为点击。
- **修复：大图左右滑动切图**：`.vimg` 补 `touch-action: none`（否则移动端横向滑动被浏览器当返回手势吃掉）；并去掉「抽屉展开时禁止滑动」的守卫，抽屉打开时也能在图片上横向滑动切上一张/下一张。
- **大图「查看原图」按钮旁显示图片存储大小**：取自后端 `size_bytes`，格式化为 KB/MB 展示（如 `1.2 MB`）。

## v4.9.78

- **底部抽屉改为按方向手势**：上拉即展开、下拉即关闭，不再依赖起始位置/中途回弹，避免误触手机后台手势条。
- **大图支持左右滑动切换**：手指（或鼠标）在图片上横向拖拽即可上一张/下一张，移除原来的左右箭头按钮；保留键盘 ←/→ 与计数显示。抽屉展开时滑动切换自动禁用，避免与抽屉手势冲突。
- **大图先看缩略图、按需看原图**：打开/切换大图默认加载缩略图（1024 宽），点「查看原图」才加载全分辨率原图，减少流量与误触加载。

## v4.9.77

- **大图抽屉握把改为圆形 logo 按钮**：原先的小白条被加触摸区后显得像方块、不美观，现改为 40px 圆形按钮，背景用插件 logo（`LOGO_DATA_URL`），保留 `touch-action: none` 与点按展开/收起。

## v4.9.76

- **修复分享页大图抽屉在手机端无法上拉**：抽屉用 Pointer 拖拽，但 `.vdrawer` 设了 `touch-action: pan-y`，移动端浏览器把纵向拖拽当滚动接管，导致上拉失效。现握把改 `touch-action: none` 并加大触摸命中区，且握把支持点按切换展开/收起，移动端无需精确拖拽也能开合。

## v4.9.75

- **修复分享页打开失效链接仍显示模糊/清晰按钮并弹出「世界加载失败」**：失效链接（令牌无效/过期）原本会渲染右下角 NSFW 模糊/清晰开关，且 `loadWorld` 等未 await 的加载在令牌校验失败时会弹「世界加载失败: 分享链接无效或已过期」。现模糊/清晰按钮仅在未失效时显示，且各加载函数命中「分享链接无效或已过期」时统一回退到失效页、不再弹 toast。

## v4.9.74

- **分享站过期提示不再引导用户发送 /萌绘 指令**：分享页（ShareView）、`/s/{token}` 落地页、分享 API 404 的过期文案原为「请重新发送 /萌绘 获取新链接」，改为中性提示「该分享链接已过期或不存在，请联系分享者重新分享」。（/萌绘 是生成链接的指令，不应提示给打开链接的访客。）

## v4.9.73

- **分享管理页：加筛选 + 修复过期链接可作废**：
  - 筛选工具条：状态（全部/有效/已过期）、IP 绑定（不限/已绑定/未绑定）、关键字搜索（用户/ID/IP/令牌）。筛选项变化自动回到第 1 页，列表分页作用于筛选后结果，面板标题显示「命中 / 共」。
  - 过期链接的「作废」按钮禁用并改显「已过期」：后端作废仅把 `expire_at` 置 0，对已过期链接无意义，故不再允许对过期链接点击作废。

## v4.9.72

- **分享管理页改版（对齐其他页面风格）**：原页面只有一个裸表格、与其它页面不搭。现改为与 Token 用量页一致的分区块结构——顶部汇总卡片（总数 / 有效 / 已过期 / 已绑定 IP / 未绑定 IP），下方「分享链接列表」面板内放表格，并接入 `Pager` 组件分页（可切每页条数、跳页、移动端简单分页）。后端 `share/tokens` 现返回真实 `total`（新增 `image_store.count_share_tokens`）以支持分页；分页为客户端切片（分享链接数量有限，一次拉取后分页，保证汇总卡统计真实）。

## v4.9.71

- **修复 v4.9.70 分享管理后端仍报 `Not Found: /`**：上版新注册的管理端点是字面量路由（无 `{tail}` 捕获组），而 `_handle_api` 用 `match_info["tail"]` 取路径导致退化成 `/`。现当路由无 `tail` 分组时从 `request.rel_url.path` 反推，路径正确解析为 `/share/tokens`、`/share/token/invalidate`。

## v4.9.70

- **修复：分享管理页一进入就弹「分享链接无效或已过期」**：管理端 `share/tokens`、`share/token/invalidate` 两个接口此前被分享站的 `/api/share/{tail:.*}` 路由优先截获，而分享站处理器要求 `/萌绘` 临时令牌（管理页只有 admin 口令）→ 校验失败误报失效。现把这两个管理端点注册在分享站 catch-all 之前、走 admin 鉴权，并在后端 `_dispatch` 实现对应处理（复用 `share_token_records` / `invalidate_share_token`），管理页可正常列出与作废分享链接。

## v4.9.69

- **新增管理端「分享管理」页面**：展示所有 /萌绘 临时分享链接（用户、令牌、创建/过期时间、**绑定 IP**、有效状态），支持一键作废；IP 未绑定会红色标记，方便验证单 IP 绑定是否生效。后续分享相关功能统一放此页面。
- **配置页默认全部收起**：进入配置页各分组默认折叠，展开项不再默认展开。

## v4.9.68

- **大图抽屉优化**：详情行 label 加宽至 88px 并禁止换行（NSFW 评分不再折行）；抽屉展开时点击图片/空白区域自动收起抽屉（收起后再点才关闭大图或切换 contain/cover）。

## v4.9.67

- **缩略图全面转 WebP 压缩**：`_thumb_data_url`/`_thumb_bytes` 此前对非 JPEG 原图存成 PNG（无损、体积大），改为统一 WebP（quality=72 + method=4），支持透明、浏览器全兼容，传输体积大幅减小（尤其 PNG 原图场景）。旧 Pillow 无 WebP 时降级 JPEG。分享站缩略图 URL 加 `v=2` 版本参数，强制刷新浏览器旧缓存。

## v4.9.66

- **修复：分享站首屏空白（真正根因）**：父组件用 `list.push(...)` 原地追加数据时 `items` 引用不变，VirtualWaterfall 的 `watch(() => props.items)` 永不触发 → `layout` 保持为空 → 瀑布流空白，只有改宽度触发 ResizeObserver 才出图。改为同时监听 `props.items.length`（push 场景）与 `items` 引用（整体替换场景），数据一到即重建布局。

## v4.9.65

- **修复：右下角 NSFW 模糊开关无效**：瀑布流各组件的 `nsfw` 此前硬编码为 `true`，未跟随开关状态。改为绑定 `nsfwBlurGlobal`，点击"🔞 模糊/原图"即时切换瀑布流图片的模糊与遮罩。

## v4.9.64

- **修复：瀑布流首屏空白（看不到图片，底部却显示"到底了"）**：容器宽度尚未就绪时 `rebuild` 因 `colW=0` 直接 return，导致 layout 为空。新增 `ensureLayout` 用 `requestAnimationFrame` 重试测量布局（最多 10 次），并在 items 变化时同样重试，彻底解决"改变页面宽度图片才出现"的问题。

## v4.9.63

- **分享临时链接安全加固**：
  - **单 IP 访问限制**：令牌首次访问绑定客户端 IP（X-Forwarded-For/Real-IP/peer 优先级），之后不同 IP 访问一律 404「链接已失效」，防止链接被转发扩散
  - **有效期内单链接**：同一用户有效期内再次 /萌绘 返回原链接，不重复生成
  - **令牌记录预留**：`share_tokens` 表新增 `bound_ip` 字段，token/用户/创建/过期/IP 全量落库，为后续管理端查看管理预留
  - 分享站失效页移除报错详情（s404-diag 诊断框），仅保留友好提示

## v4.9.62

- **收藏页改单瀑布流 + 悬浮筛选**：新增 `FloatFilter` 通用悬浮筛选组件（右上角毛玻璃胶囊，点击弹出选项），收藏页改为单瀑布流按「全部/我的/他人」本地过滤，不再上下分栏；图库页筛选同步改悬浮（全部/公开/私有）

## v4.9.61

- **分享站大图/滚动/UI 修复**：
  - 大图改为全屏覆盖，底部抽屉改为**覆盖式拖拽**（固定 62vh，上拉覆盖图片、下拉收起，跟手丝滑，不挤压图片大小）；操作按钮加高加大
  - 只有一张图时隐藏左右切换按钮，杜绝切图后"加载中"卡死
  - 锁死页面滚动（只保留瀑布流容器滚动），消除双滚动条；触底改为哨兵 IntersectionObserver 触发，加载中显示转圈动画，到底显示提示
  - 点击图片可切换 contain/cover 适配

## v4.9.60

- **分享站 UI 重构**：
  - 瀑布流卡片精简：去掉点赞/收藏/删除等按钮，只保留图片 + 关键信息（发布人/时间渐变叠层、公开私有状态角标），操作全部移入大图
  - 大图查看器底部新增半透明毛玻璃抽屉（可上拉/收起）：展示发布人（头像+名字）、发布时间、尺寸、工作流类型（文生图/图生图）、NSFW 评分（分级着色）、标签（Naive UI Tag 组件美化），触发词不展示
  - 操作按钮按上下文显示：图库=公开/私有切换+删除，回收站=恢复；点赞/收藏统计按钮进抽屉

## v4.9.59

- **修复：收藏列表越权展示私有图**：他人收藏的图必须是公开的才在「收藏」tab 展示（自己收藏的私有图仍可看）。此前作者把图转私有后，收藏列表仍会列出该图，但 `img` 接口对非 owner 私有图返回 403 → 列表看得见、点开破图。

## v4.9.58

- **分享站 header 窄屏适配**：小屏（≤420px）隐藏有效期文字、收紧间距，用户名超长省略号截断，避免品牌+版本号+主题按钮+用户信息挤爆一行。

## v4.9.57

- **分享站顶部加主题切换 + 版本号展示**：header 右侧新增深/浅色切换按钮（🌙/☀️，复用 `useTheme` 与 AstrBot 联动，与主控制台一致），品牌名旁展示插件版本号 `PLUGIN_VERSION`。

## v4.9.56

- **分享站移动端下拉刷新**：`VirtualWaterfall` 支持下拉手势刷新（顶部向下拉阻尼反馈→松手刷新→回弹），非 passive touchmove 阻止浏览器橡皮筋/页面级刷新，`overscroll-behavior: contain` 隔离滚动。世界/图库/收藏/回收站全部接入。

## v4.9.55

- **分享站瀑布流改为虚拟滚动（去掉分页）**：新增 `VirtualWaterfall` 组件——CSS 多列响应式布局 + 绝对定位 + 窗口虚拟化（只渲染可视区附近的卡片），基于图片宽高比精确计算高度，数据量大时 DOM 数量恒定、滚动流畅；触底自动加载更多（无限滚动），移除「加载更多」按钮。世界/图库/收藏/回收站全部接入。

## v4.9.54

- **分享站（/萌绘）全面重构，移动端优先**：
  - 底部悬浮导航（世界/图库/收藏/我的），整体按移动端重新布局，PC 端自适应；
  - 图片改为瀑布流（CSS 多列自适应：窄屏 2 列、宽屏自动加列）；
  - Tab 同步到 URL 路由（`?share_t=xxx&tab=gallery`），刷新保持当前页；修复「刷新后图库不显示、需手动切换公开/私有才出现」的 bug（原 `setVis` 相同值直接 return 不加载）；
  - 分页：触底自动加载更多 + 「加载更多」按钮；
  - 回收站移入「我的」二级页面；
  - 大图查看器默认加载原图，支持左右切换、全屏查看；
  - NSFW 图模糊展示（参考 WebUI：全局开关 localStorage 记忆，点击查看原图）；
  - 弹窗/确认改用 Naive UI（NModal/useDialog/useMessage），不再用 alert/confirm；
  - 用户头像：新增 `/share/avatar/{uid}` 接口（本地缓存 `data_dir/avatars/{uid}/`，无缓存时从 QQ 头像接口拉取并保留历史记录），前端展示并回退 QQ 头像直链。

## v4.9.53

- **修复分享站回收站图片 404**：`_handle_share_img` 此前对 `deleted=1`（回收站）的图片直接返回 404，导致回收站缩略图裂图。现改为：owner 可预览回收站/私有图；非 owner 仅能查看公开且未删除的图。

## v4.9.52

- **修复 `/萌绘` 链接模式下分享令牌被脱敏**：链接模式（`mode=link`）发送纯文本 URL 时，陪伴插件（`astrbot_plugin_private_companion`）的发送前敏感凭据脱敏会把 `?token=xxx` 替换成 `?token=[密钥已隐藏]`，导致用户点击链接必然失效。现将分享链接参数名由 `token` 改为 `share_t`（不含 token/key/secret 等脱敏关键词），前端解析、后端 `_share_token_from`、引导页跳转同步改为 `share_t`（并兼容旧 `token` 参数）。二维码模式为图片不经过文本脱敏，不受影响。

## v4.9.51

- **修复 `/萌绘` 分享站「接口 200 却始终显示链接已失效」的真正根因**：`ShareView` 的 `getJ/postJ` 用 `!r.ok` 判断请求是否成功，但 `apiGet/apiPost` 成功时返回的已是解包后的 `data`（对象），**该对象没有 `.ok` 字段**，导致 `!r.ok` 恒为真 → 每次请求都被误判为失败 → 页面永远显示「链接已失效」。此 bug 自分享站上线即存在，正是「一路坏过来」的根本原因。已改为直接返回 `apiGet/apiPost` 的结果（成功返回 data，失败抛出 Error）。

## v4.9.50

- **分享站失效页显示诊断信息**：页面显示「链接已失效」时，同时显示当前完整 URL、解析到的 token、后端错误，便于直接定位是「URL 无 token」「token 解析失败」还是「后端拒绝」。另新增 `/s/{token}` 后端渲染引导页：token 放路径（扫码不易丢），由 JS 校验通过后拼出标准分享站地址跳转。

## v4.9.49

- **回退分享链接 URL 格式到 hash 内 query（`/#/share?token=xxx`）**：v4.9.48 把 token 改到路径（`/#/share/TOKEN`）是错误决定，破坏了向后兼容——缓存中旧版本 JS（v4.9.34~v4.9.47）只认 hash 内 query、不认路径参数，导致扫码新链接后页面 token 解析为空显示失效。现回退到 v4.9.34 起的兼容格式，所有版本 JS 都能直接解析进分享站；新 JS 仍保留 cookie + 多渠道兜底作为加固。

## v4.9.48

- **分享链接 token 改为路径参数传递（`/#/share/{token}`）**：此前 token 放在 hash 内的 query（`#/share?token=xxx`），扫码工具/浏览器对 hash 内 query 的处理容易把 token 丢弃，导致页面 token 为空、`me` 虽成功却仍显示「链接已失效」。现将 token 放入 hash 内路径（`/share/:token`），路径参数几乎不会被扫码工具改动；前端解析优先 `route.params.token`，并兼容旧格式 query 链接。

## v4.9.47

- **修复 `/萌绘` 分享链接「扫码即失效」的真正根因**：`create_share_token` 此前把 `ensure_user` 与 `INSERT share_tokens` 放在同一个 try 块，若 `ensure_user` 抛异常则 INSERT 不执行，令牌只写入内存，插件重启后内存清空、SQLite 中也没有该令牌 → 扫码必失效。
  - `INSERT share_tokens` 改为独立 try 并优先执行，令牌**一定持久化到 SQLite**（重启/多实例均可查到）；`ensure_user` 单独 try 不影响写入；
  - `get_share_token` 在内存与 SQLite 均查不到时打详细诊断日志（token 前缀、长度、内存令牌数），便于定位是否多实例/未持久化。

## v4.9.46

- **分享站 token 多渠道兜底 + 失效判定修正**：
  - 后端 `_share_token_from` 支持 **query → cookie → Authorization** 三级取令牌，前端把分享令牌写入 cookie（同源自动携带），任何一次请求漏带 query token 也不会 401；
  - 前端 `ShareView` 只有 **me 校验失败才显示「链接已失效」**，世界/图库/收藏等接口局部失败只 toast 提示具体错误，不再误判整页失效（此前 world 接口一报错就整页变失效，掩盖了真实问题）。

## v4.9.45

- **分享站 token 传递彻底加固**：
  - 后端 `_share_token_from` 改为**优先取 URL query 的 token**（分享链接的令牌在 query），仅在 query 无 token 时才回退 Authorization 头，确保独立 WebUI 的管理口令绝不会顶替分享令牌；
  - 前端 `ShareView` 分享令牌解析改为「hash 内 query → hash 内原始 query → location.search」三级兜底，并缓存到模块级 `sharedToken`，`getJ/postJ/imgUrl` 统一使用同一令牌，不再受路由变化影响；
  - 分享令牌始终按 `expire_minutes` 过期。

## v4.9.44

- **修复 `/萌绘` 分享站「进入后约 1 秒变链接已失效」**：分享站 API 请求此前会把独立 WebUI 的访问口令（localStorage 中的 `anima_standalone_token`）放进 `Authorization` 头，后端 `_share_token_from` 优先取 header 的 token，拿管理口令去校验分享令牌 → 查不到 → 401 → 前端误判「链接已失效」。实际分享令牌有效，`expire_minutes` 配置也正常。
  - 前端 `apiGet/apiPost/apiRaw/standaloneRequest` 增加 `token` 覆盖参数；
  - `ShareView` 的 `getJ/postJ` 显式用 URL 中的分享令牌，不再使用 localStorage 管理口令；
  - 分享令牌按 `expire_minutes` 正常过期，不再被秒级误判。

## v4.9.43

- **修复 WebUI「备份数据库」导出缺表**：备份此前直接读取主文件 `gallery.db`，在 WAL 模式下会漏掉尚未合并进主文件的新建表/数据（如 `users` 表），导致下载的备份看似"没有 users 表"。改为使用 SQLite online backup API 导出完整快照（自动包含 WAL 内容），备份与活库完全一致。

## v4.9.42

- **`_init_db` 每个建表/索引步骤单独打日志**：`users` 表及所有表/索引的创建均逐条记录 `[图库] 建 xxx 成功/失败`，失败不再被吞掉，AstrBot 日志可直接看到是哪一步、什么原因失败，便于定位 `users` 表建不出来的根因。

## v4.9.41

- **修复 WAL 残留导致建表静默失败（users 表建不出来的真正根因）**：
  - `ImageStore.close()` 增加 `PRAGMA wal_checkpoint(TRUNCATE)`，关闭连接前把 WAL 中未合并的数据合并回主库；
  - 插件 `terminate()` 现在会调用 `self.gallery.close()`（此前从不关闭图库连接，停止/卸载时必然残留 `-wal` 文件）；
  - 残留的 WAL 会让重装后的 SQLite 打开库状态异常，`_init_db` 建表（users 等）静默失败，本版本根治该问题。

## v4.9.40

- **修复 `users` 表在真机上无法被建出（`/萌绘` 扫码链接失效的真正根因）**：原 `_init_db` 把所有建表放在一个 try 块中，任何一条语句失败都会阻断后续建表，导致 `users` 表和 3 个用户维度索引（`idx_images_user` 等）永远建不出来，且失败的具体信息被 except 吞掉。改为在 except 块内追加**独立 try 兜底建 users 表 + 三个用户维度索引**，每条逐条执行并打成功/失败日志，下次即可定位是哪条 SQL 在该数据库上失败。

## v4.9.39

- **分享链接 token 增加内存兜底，彻底解决「扫码显示链接已失效」**：`create_share_token` 将令牌同时写入进程内存，`get_share_token` 优先从内存校验（同一进程内创建→校验必然一致），再回退 SQLite。此前 token 写入 SQLite 后在校验端查不到（日志无任何异常），导致 `/萌绘` 生成的链接扫码必失效；现在即使 SQLite 读写出现不一致，分享站也能正常访问。失效令牌自动从内存清理。

## v4.9.38

- **分享链接失效问题增加诊断日志**：后端在分享令牌无效时记录实际收到的 token（长度/前缀）与请求 query；前端 `ShareView` 在 token 为空或接口请求失败时向浏览器控制台打印完整 URL 与解析结果。用于定位「扫码进入显示链接已失效」是前端未携带 token 还是后端查无此令牌。

## v4.9.37

- **`/萌绘` 仅限私聊使用**：群聊中发送 `/萌绘` 会收到提示「该功能仅支持私聊使用」，不再生成分享链接。分享链接为个人专属（含本人图库/收藏），避免在群里泄露。

## v4.9.36

- **用户表 `first_seen` 回填历史数据**：`ensure_user` 首次登记某用户时，会按其 QQ 号从历史出图（`images`）、点赞（`image_likes`）、收藏（`image_favorites`）记录中取最早时间作为首次使用时间，用户表上线前的存量数据可完整追溯；已登记用户若发现更早历史时间也自动校正。另为三个表新增 `user_id` 索引，保证回填与用户维度统计的查询效率。

## v4.9.35

- **新增用户表（users），集中维护用户元数据**：此前用户身份散落在图片/点赞/收藏/分享令牌各表的 `user_id` 字段，无独立用户实体。现新增 `users` 表（QQ 号、昵称、平台、首次使用时间、最近活跃时间），并在以下入口自动登记：出图/图片入库（`archive_image`）、分享站点赞（`like`）、收藏（`favorite`）、生成 `/萌绘` 分享链接（`create_share_token`）。
  - 首次使用指令即创建用户记录，之后每次活动更新昵称与最后活跃时间；
  - 分享站「个人中心」新增用户信息卡（昵称、UID、首次使用、最近活跃）；
  - 图片/点赞/收藏等业务数据的归属仍由各表自身 `user_id` 承载，用户表仅作为元数据，无需迁移。

## v4.9.34

- **修复 `/萌绘` 分享链接打开即「链接已失效」**：生成链接时 token 放在 hash 外（`/?token=xxx#/share`），而分享站使用 Vue Router hash 路由，`route.query` 只解析 hash 内的 query，导致 token 取不到被误判为无效。
  - 后端链接改为 `/#/share?token=xxx`（token 放入 hash 内）；
  - 前端 `ShareView` 增加从 `window.location.search` 兜底读取 token，兼容旧格式链接。

## v4.9.33

- **`/萌绘` 二维码颜色可配置**：新增 `share_webui.qr_fill_color` 配置项（HEX 色值），默认使用插件主题粉 `#ff8fb3`；在配置页「分享 WebUI」分组可改（如 `#000000`）。背景固定为白色，非法色值自动回退主题粉。

## v4.9.32

- **修复 `/萌绘` 二维码发送报 `OSError: File name too long`**：aiocqhttp 后端不支持 `base64://` 内联图片（会把整个 base64 串当作文件路径读取导致文件名过长）。改为先把二维码 PNG 写入插件 `temp/` 目录，再用本地文件路径发送（与出图流程一致）；写入/发送失败时回退为纯文本链接。

## v4.9.31

- **修复 `/萌绘` 二维码发送报 `AttributeError: 'Image' object has no attribute 'startswith'`**：`cmd_meng_share` 把 `Image(...)` 组件对象误传给 `event.image_result()`（其参数应为 url/路径/base64 字符串），已改为直接传 `"base64://" + b64` 字符串。

## v4.9.30

- **修复 `/萌绘` 二维码发送报 `NameError: name 'base64' is not defined`**：`cmd_meng_share` 生成二维码时使用 `base64.b64encode` 但 `main.py` 顶部缺少 `import base64`，已补上。该问题影响二维码模式（mode=qrcode，默认）发送分享链接。

## v4.9.29

- **`/萌绘` 二维码中心默认使用插件内置 logo**：`logo` 字段留空时，二维码中心的默认 logo 由程序绘制的「萌」字改为直接使用插件根目录的 `logo.png`（缺失时仍回退「萌」字兜底）。如需自定义，仍可填写本地图片路径覆盖。

## v4.9.28

- **`/萌绘` 白名单改进**：
  - 白名单输入框改为多行（textarea），与发图白名单一致，便于按行/逗号分隔填写多个用户 ID。
  - 管理员默认豁免：配置了白名单时管理员无需填入自己的 ID 即可使用 `/萌绘`（与其他功能的管理员豁免逻辑一致），普通用户仍需在白名单内，留空则所有人可用。

## v4.9.27

- **尺寸比例预设（draw_ratio）支持自动恢复默认**：`draw_ratio` 被清空/为空时，插件启动会自动从 `_conf_schema.json` 恢复内置的 9 个尺寸比例预设（方形 1:1、竖版 3:4 / 2:3 / 9:16、横版 4:3 / 3:2 / 16:9、长图 1:2、超宽 21:9），避免用户误清空后「竖版/横版/9:16」等比例词不再触发。

## v4.9.26

- **修复「分享 WebUI」配置分组不显示**：`share_webui`（`/萌绘` 指令配置）在 `_conf_schema.json` 中被错误地嵌套在 `webui_standalone` 对象内部（非顶层键），而 WebUI 配置页的分组只渲染顶层配置项，导致该配置项在配置页完全无法显示。已将 `share_webui` 提升为顶层配置键，配置页「🔗 分享 WebUI」分组（默认展开）现在可正常编辑启用开关、对外域名、链接有效期、发送方式（二维码/链接）、白名单、二维码 logo 六项。

## v4.9.25

- **「分享 WebUI」配置独立成组**：`share_webui`（`/萌绘` 指令）相关配置项从配置页折叠的「其他」分组中独立为「🔗 分享 WebUI」分组，并在进入配置页时默认展开，无需再展开「其他」分组即可直接编辑启用开关、对外域名、链接有效期、发送方式（二维码/链接）、白名单、二维码 logo 六项配置。

## v4.9.24

- **新增「用户级独立分享 WebUI」（`/萌绘` 指令）**：用户发送 `/萌绘` 获得一条带过期时间的临时链接或二维码（二维码中心带 logo），扫码进入独立分享站。
  - 分享站含「世界 / 图库 / 收藏 / 个人中心」：世界为公开图按热度(点赞+收藏)降序；图库支持公开/私有筛选、收藏、设公开/取消公开、删除(回收站)、点赞；收藏分「自己的 / 其他人的」；个人中心含统计与回收站恢复。
  - 点赞 / 收藏均落库（按用户 + 时间记录），列表缩略图、大图查看器（图生图可切换参考图/结果图、「查看原图」加载原图）、ESC 与点击空白关闭。
  - 后台可配域名、有效期、发送方式(二维码/链接)、白名单、logo；链接过期后接口失效并返回好看的 404 页面，需重新发送指令获取新链接。
  - 分享站由独立 WebUI 服务承载（同域直连、与独立服务 admin token 解耦），开启 `share_webui` 即自动拉起服务。

## v4.9.23

- **修正工作流 LoRA 展示位置**：列表卡片不再展示「可用 LoRA」；改为在大图详情右侧信息栏展示，并同时保留「预设 LoRA」（默认 LoRA）与「可用 LoRA」（按底模从全局库匹配）。
- **大图查看器恢复关闭方式**：`ItemViewer` / `ImageViewer` 补回 `Esc` 关闭，以及点击图片或左侧空白处关闭；图片切换（左右箭头）不受影响，参考图点击仅交换主图、NSFW 揭示按钮不再误触发关闭。

## v4.9.22

- **工作流大图详情不再展示「预设 LoRA」字段**：点击工作流卡片打开大图详情时，右侧信息区移除「预设 LoRA」一行（LoRA 仍可在编辑弹窗以图形化下拉配置）。顶部说明文案同步去掉「查看可用 LoRA」。

## v4.9.21

- **大图模式支持左右切换看图（工作流 / LoRA / 图库 / 出图记录）**：
  - 大图查看器内新增左右两侧箭头按钮（点击切换）与键盘 `←` / `→` 切换，角落显示计数器「当前 / 总数」。
  - 在列表内（当前页）逐张浏览上一张 / 下一张，到边界时箭头禁用（不循环）。
  - 焦点在输入框（如打标签）时忽略方向键，避免冲突。
  - 图库 / 出图记录复用 `ImageViewer`，将加载 watch 改为同时监听 `sha/refSha`，切换时自动重拉大图与元数据；工作流 / LoRA 复用 `ItemViewer`，改为按列表索引导航、内部解析封面文件。

## v4.9.20

- **封面支持拖拽上传与任意图片直链下载**：
  - 工作流 / LoRA 卡片封面区直接拖入图片即可设置封面（拖拽时高亮提示「松开设置封面」）。
  - 「传封面 / 上传封面」按钮改为弹窗：支持本地选文件 / 拖拽，以及**粘贴图片直链下载**（不限 C站，魔搭、HuggingFace 等任意图片地址均可）。
  - 直链下载后端做协议 / 图片类型 / 大小（20MB）校验，复用已验证的 `lora/fetch` 路由（`direct_image` 分支），规避新增路由在前端桥接层的 404 风险。
  - C站「抓取」结构化能力（触发词 / 底模 / 描述 / 多候选选图）保持不变。

## v4.9.19

- **工作流编辑弹窗的 LoRA 下拉按底模筛选**：下拉选项只显示与工作流底模匹配（或底模为空=通用）的 LoRA；已选但库中不存在/底模不匹配的名称会保留显示并标记「库中不存在或不匹配当前底模」，避免老配置丢失、仍可编辑。

## v4.9.18

- **修复工作流编辑弹窗残留上一个工作流的采样器数据**：打开新编辑弹窗时未重置「文件默认值」提示（`samplerHint`），导致显示了上一个工作流读取到的 steps/cfg/denoise。现 `openForm` 打开弹窗时重置提示与加载态。

## v4.9.17

- **修复「读取采样器参数」报 `No module named 'workflow_builder'`**：`standalone_webui.py` 与 `webui_api.py` 中 `import workflow_builder` 是顶层导入，但 `workflow_builder` 是插件包内模块，顶层导入失败。已改为相对导入（`from . import workflow_builder`，带回退）。
  - ⚠️ 改动 `standalone_webui.py` / `webui_api.py`（依赖模块），**需完整重启 AstrBot**。

## v4.9.16

- **修复独立 WebUI（standalone，端口 18848）下「读取采样器参数」报 `config 必须是对象`**：
  - 根因：独立 WebUI 的 `/config` POST 由 `standalone_webui.py` 的 `_dispatch` 直接处理，**不经过** `webui_api.save_config`。此前把 `_read_sampler` 分支加在 `webui_api.save_config` 里，独立 WebUI 根本不会走到，前端 POST `{_read_sampler:true}` 时因没有 `config` 字段而报错。
  - 修复：在 `standalone_webui.py` 的 `/config` POST 分支增加 `_read_sampler` 处理（读取工作流文件采样参数）。
  - main.py 的依赖模块强制重载机制扩展到 `standalone_webui.py`，减少重启依赖。
  - ⚠️ 本版本改动 `standalone_webui.py`（依赖模块），**需完整重启 AstrBot**（仅热更新无法加载该模块新代码）。

## v4.9.15

- **采样器参数读取改用 POST body 传参**：`/config` GET 的 query 参数在前端页面桥接链路中可能丢失（导致接口返回整个插件配置而非采样参数）。现改为 **`POST /config` + body `{ "_read_sampler": true, "workflow_name": "xxx" }`** 读取工作流采样参数——POST body 在桥接链路中传递可靠（`save_config` 长期验证正常）。前端「读取文件中的采样器参数」按钮改走该通道。
  - 保留 `get_config` 的 GET query 分支作为双保险（若 query 正常也可用）。

## v4.9.14

- **采样器参数读取的诊断与提示优化**：
  - 后端 `get_config` 的 `workflow_sampler` 分支增加日志（`[WebUI] 读取采样器参数: workflow_name=...`），便于确认 query 是否到达后端。
  - 前端增加「返回了插件配置」识别：若 `/config?workflow_sampler=...` 返回的是整个插件配置（说明后端 `get_config` 未启用该分支，即 `webui_api.py` 未热更新/未重载），会明确提示「请确认插件后端已更新到 v4.9.12+ 并重载插件」，不再误报成功。

## v4.9.13

- **修复「读取采样器参数成功但不填充输入框」**：
  - 根因：后端 `get_config` 的 `workflow_sampler` 分支未生效时（webui_api 未热更新到 v4.9.12），`/config` 返回的是整个配置对象，前端旧逻辑把"非 error 响应"误判为成功，但拿不到 `steps/cfg/denoise`，导致不填充且误报成功。
  - 前端现改为**只有真正读取到 steps/cfg/denoise 才算成功**：字段为空/未设置时自动填入（不覆盖用户已填值）；并在「从工作流文件读取」下方**显示文件默认值**（如 `文件默认值：steps 28　cfg 7　denoise 0.6`），即使不填充也能看到。
  - 若后端未更新（返回整个配置），会明确提示「插件后端未更新到 v4.9.12+」而非误报成功。

## v4.9.12

- **采样器参数读取改用已验证可用的 `/config` 路由**：v4.9.10 新增的 `/workflows/sampler` 路由在前端桥接的候选路径上存在兼容问题（即使路由已注册，部分环境的 bridge 对新增子路径请求仍返回 404）。现改为**复用 `/config` GET 接口**——query 带 `workflow_sampler=<工作流文件名>` 时返回该工作流的采样器参数（steps/cfg/denoise），前端「读取文件中的采样器参数」按钮改走该接口。`/config` 是长期验证可用、WebUI 每次加载都会成功请求的路由，此改动无需重启/额外依赖。
  - 原 `/workflows/sampler` 路由保留（无害）。

## v4.9.11

- **修复「新增 API 路由在热更新后不注册（404）」**：v4.9.10 新增 `/workflows/sampler` 路由后，AstrBot 热更新只重载插件主模块 `main.py`，不会重载依赖模块 `webui_api.py`，导致新路由不注册、WebUI「读取采样器参数」报 `Not Found: /workflows/sampler`。现改为初始化时强制 `importlib.reload(webui_api)`，热更新后新路由立即生效，**无需完整重启 AstrBot**。
  - 更新到本版本后，在 AstrBot 里**重载一次插件**（或触发一次热更新）即可生效，无需重启。
  - 后续凡新增 API 路由的版本，都会依赖此机制自动生效。

## v4.9.10

- **WebUI 工作流编辑弹窗新增「采样器参数」区（steps / cfg / denoise）**：
  - 工作流配置新增 `default_steps` / `default_cfg`（出图时覆盖采样器节点的步数与 CFG），各配「不注入」开关（`steps_off` / `cfg_off`，类似 denoise 的不注入机制，勾选后沿用工作流文件原值）。
  - 「↻ 读取文件中的采样器参数」按钮：根据工作流文件名读取采样器节点默认值，自动填入 steps / cfg / denoise（denoise 仅当未勾选「不注入」时填充）。
  - 后端新增 `workflow_builder.get_sampler_defaults` / `set_sampler_params` 与 WebUI API `GET /workflows/sampler`；`_do_draw` 出图时按配置注入 steps / cfg。
  - denoise 说明同步优化（可读取文件中的值作为默认）。

## v4.9.9

- **LoRA 新增「工具」分类**（用于加速、细节增强、质量提升类 LoRA）：
  - 配置 schema（`_conf_schema.json`）LoRA 分类可选值增加「工具」。
  - `/绘图lora [角色|风格|工具]` 指令支持按「工具」分类筛选。
  - LLM 工具 `comfyui_loras` 的描述补充「工具」分类（加速/细节增强类效果可传 工具 缩小范围）。
  - WebUI LoRA 页：分类筛选栏新增「工具」按钮，编辑表单分类下拉新增「工具」选项。
  - 简单帮助文本同步更新。

## v4.9.8

- **修复停用工作流在绘图入口未被拦截的问题**：v4.9.7 的停用检查在 `_do_draw`（`/画 /绘图 /draw` 等绘图真正入口）走 `fallback_on_missing=True` 容错路径，导致显式指定停用工作流时被**静默回退**到默认工作流而非提示。现新增 `intercept_disabled` 参数：只要本次请求显式指定了工作流名（指令或 LLM 传入），命中已停用工作流就直接拦截提示「工作流「xx」已停用，无法使用」；仅未指定工作流的自动/默认选择才回退跳过停用项。`cmd_draw_wf` 的预校验（`fallback_on_missing=False`）也已能正确拦截。

## v4.9.7

- **新增工作流启用/停用功能**：
  - 工作流配置新增 `enabled` 字段（默认 true，`_conf_schema.json` 工作流模板）。
  - 停用的工作流不可使用：用户显式指定（`/画 xxx`、`/draw --wf xxx`、`/绘图工作流 set xxx`）会提示「已停用」；自动回退/默认工作流选择会跳过停用的，从剩余可用工作流中挑选。
  - 指令 `/绘图工作流`（`/workflows`）支持 `enable <名称>` / `disable <名称>`（中文 `启用` / `停用` / `禁用`）切换，列表会标注「【已停用】」。
  - WebUI 工作流页：卡片显示「已停用」标签 + 快捷「启用/停用」按钮；编辑表单新增「启用该工作流」开关。

## v4.9.6

- **修复致命语法错误导致绘图/图库功能完全不可用**：v4.9.4 新增 `set_global` 时，把 `set_visibility` 方法内 `try` 块的 `except` 截断了，导致 `image_store.py` 在 `set_global` 定义处报 `SyntaxError: expected 'except' or 'finally' block`，整个插件模块无法加载（`cmd_draw_wf` 等一切功能报错）。已补回 `set_visibility` 缺失的 `except` 块。

## v4.9.5

- **重制图库静态帮助图（`assets/gallery_help.png`）**：基于「UI参考图/28C52ED...webp」底图（白毛猫耳娘）+ 霞鹜文楷萌字体，半透明面板露出背景图；指令全部单独一行、说明通俗易懂、补全「一次打多个标签」示例（`/图库 打标签 3 合照 猫娘`）；右上角 150px 项目 logo；新增页脚提示「群聊搜不到的图，可先在私聊搜到记下序号，回群聊直接 /图库 取图 <序号> 也能发出来」。绘图帮助图 `assets/draw_help.png` 保持原样。
- **新增 `_new_help/` 帮助图生成模板与脚本**（HTML 模板 `gallery_help.html`、截图脚本 `gen_screenshots.py`、霞鹜文楷 woff2 字体、底图/logo 依赖），后续可直接改模板重跑脚本更新帮助图；原版帮助图备份为 `_new_help/gallery_help_old.png`。
- **文字帮助（`/图库帮助`）同步**：补充「跨会话取图」小技巧说明（群聊搜不到的图，先私聊记下序号，回群聊直接取图也能发）。

## v4.9.4

- **新增 `/图库 全局 <序号>` / `/图库 取消全局 <序号>`（别名 `global` / `unset_global`，中文「开放/撤全局」）**：
  - 设为「全局」后，这张图在**任何群聊的列表/搜索里都能看到**（跨会话/跨群共享），不再局限于原会话。
  - 与「公开」的区别：**全局图他人只能看（列表/搜索可见），不可检索/发送**——发送/取图/召回仍仅作者本人可操作；「公开」图他人可检索/发送。
  - 私有（默认）→ 全局 → 公开，可见性逐级开放，权限隔离不变（打标签/改可见性等修改操作仍仅图主/管理员）。
  - 存储层新增 `is_global` 字段（兼容旧库自动补列），列表/搜索/取图定位纳入全局图，标签召回保持仅作者（他人不可召开发图）。
- 图库帮助（`/图库帮助`）与未知子命令列表同步更新全局说明。
- 说明：v4.9.3 的静态帮助图（`assets/draw_help.png` / `gallery_help.png`）未替换，AI 生成的草稿图已清理删除，原图完好保留。

## v4.9.3

- **同步更新文字帮助（`/drawhelp`、`/绘图帮助`、`/图库帮助`）以反映新增功能**：
  - `/drawhelp` 与 `/绘图帮助`：补充说明 `/绘图 | /绘画 | /生图 | /画图 | /作画 | /画画` 等中文触发词**首 token 命中已知工作流即用作工作流名**（如 `/绘图 动漫转真人`），以及「锁定提示词」工作流支持只传图/引用图 + 工作流名（无需写提示词）。
  - `/图库帮助`：更新「群聊仅展示本群做的图」为**「群聊展示本群做的图 + 所有公开图（公开图跨群共享）」**，并强调公开图任何群聊的列表/搜索都能找到；「保存」明确说明同时加入收藏列表与打标签。
- **静态帮助图**（`assets/draw_help.png` / `assets/gallery_help.png`）未替换（保留原图避免 AI 生成水印）。如需新版静态图，请基于文本内容自行设计替换。

## v4.9.2

- **修复「帮我收藏一下」只打标签不加入收藏列表**：`archive_user_image`（收藏用户/引用图入库）此前只归档图片并打标签，但没有设置 `starred=1`，导致 LLM 工具 `comfyui_gallery` 的 `save` 模式与指令 `/图库 保存` 收藏后图不在「收藏列表」里。现改为归档成功后自动加入收藏列表（`starred=1`，收藏图永不参与 LRU 淘汰）。现在引用图片说「帮我收藏一下」会同时完成入库 + 收藏 + 打标签。

## v4.9.1

- **公开图开放到群聊/全局**：图片被 `/图库 公开` 设为公开（is_public=1）后，在所有群聊的「列表」「搜索」里也能找到（此前仅限原会话内可见），跨会话全局共享；私有图仍仅本人可见。
- **图库列表不再总显示「用户」列**：普通「列表/搜索/收藏列表」均不显示用户列（本来就是自己的图）；只有管理员用「全部/全库」子命令时才显示用户归属列。渲染表格也按是否有用户数据动态生成列。
- **图库表格序号列加宽**：序号列 min-width 加宽且禁止换行，3 位以上数字序号不再被挤断换行（`assets/gallery_t2i.html` 与内置兜底模板同步）。

## v4.9.0

- **支持「无提示词 / 固定提示词」工作流**（如动漫转真人只需传图/引用图即可出图）：
  - 工作流新增配置字段 `require_prompt`（false=锁定提示词，用户无需传词）、`default_positive` / `default_negative`（固定提示词）。
  - 锁定提示词（`require_prompt=false`）时：配置了固定提示词则覆盖工作流 JSON 内的提示词；未配置则沿用工作流 JSON 内固化好的提示词；用户传了提示词会被静默忽略。
  - 不锁定时：用户未传提示词会用固定提示词兜底；都没配则拦截提示。
  - 固定提示词（default_positive/negative）跳过翻译、LLM 改写与 LoRA 预设/触发词注入，保持作者配方不被污染。
  - 提示词节点注入改为「非空才写」，避免锁定且走 JSON 原值时把固化提示词清空；`node_id` 未配置时依旧静默跳过。
- **图生图工作流必须有参考图**：配置了 `image_node`（参考图节点）的工作流，若消息图/引用图都没取到，直接拦截并提示「需要参考图」，不再回退默认工作流或让无参考图的图生图裸跑。
- **「画」系指令支持首 token 工作流名**：`/绘图|/绘画|/生图|/画图|/作画|/画画` 与 `/画` 一致，首 token 命中已知工作流即拆出作为工作流名（如 `[图片] /绘图 动漫转真人`），未命中仍整句当提示词，不影响原有用法。
- **WebUI 工作流页（新版）LoRA 配置图形化**：默认 LoRA 由文本 textarea 改为条目列表——LoRA 名下拉（可搜索，从全局 LoRA 库选择）、权重数字、启用/停用开关，支持「＋ 添加 LoRA」/「删除」；新增「↻ 刷新 LoRA 列表」按钮，可在后台新增 LoRA 后手动刷新下拉选项。库中已不存在的旧条目会标记「库中不存在」保留可编辑，避免老配置丢失。保存时序列化回后端兼容的 `loras_text`（名称|权重|0/1）。插件配置页仍是原 textarea 形式，不受影响。
- **WebUI 工作流类型筛选**：新增「全部 / 文生图 / 图生图」筛选，按是否配置参考图节点（`image_node`）自动判定类型，无新增配置字段；卡片也展示类型标签。

## v4.8.0

- **修复群聊 NSFW 拦截时绘图崩溃**：`_uid`（发送者 ID）原本只在「出图成功」分支赋值，但 `oplog` 记录（含 user_id）在 NSFW 拦截分支也会执行，导致群聊图片被 NSFW 护栏拦截时触发 `UnboundLocalError: cannot access local variable '_uid'`，整个 `cmd_draw_wf` 处理函数抛异常。已将 `_uid` 提到生图主流程统一初始化（`get_sender_id` 兜底 `anon`），两个分支均可用。

## v4.7.23

- **修复回到顶部/去底部按钮无响应**：移动端 MobileShell 为页面级滚动（`min-height:100dvh`，内容超出时整个 body 滚动），但按钮此前把滚动目标错指向了 `.ms-content`（其内部 `overflow-y:auto` 在无固定高度父级下不产生滚动）。改为不传 scrollTarget，直接滚动 `window`，按钮点击即生效。

## v4.7.22

- **修复限额页报错**：v4.7.21 把 QuotaView 的 `NButton` 误从 import 删除，导致表格操作列渲染时 `ReferenceError: NButton is not defined`。已恢复 import。
- **回到顶部/去底部按钮改为移动端专属**：PC 端不再显示该悬浮按钮（PC 端内容区用侧边栏/滚轮即可），仅在移动端 MobileShell 右下角保留。

## v4.7.21

- **移动端与 PC 操作面板/交互优化**：
  - 全局新增**回到顶部 / 去底部**悬浮按钮（右下角，移动端滚动 `.ms-content`，PC 端滚动 `.app-content`），新组件 `ScrollJumpButton.vue`。
  - **Token 用量页**：临时隐藏「重置统计」按钮（PC 同样隐藏）；「刷新」「日期单选」「合并插件记录」移动端收进底部操作弹窗面板，日期单选在窄屏自动换行；各表格首列加宽（场景/模型/用户/明细）；全部表格包一层横向滚动容器 + `scroll-x`，明细表格不再超出界面。
  - **生图限额页**：临时隐藏「重置全部次数」按钮（PC 同样隐藏）；「刷新」移动端收进操作弹窗面板；用户表格移动端加高（`panel-table min-height:480px` / `table-wrap min-height:420px`），短屏也能看到更多行。
  - **LoRA 页**：操作弹窗面板内的底模 / 分类筛选单选按钮改为自适应换行，不再超出屏幕。
  - **日志页**：「刷新」与「出图记录 / 操作日志 / 运行日志」切换移动端收进操作弹窗面板；出图记录表格移动端加高（`table-scroll min-height:520px`），一屏可看更多条。

## v4.7.20

- **修复移动端 WebUI 崩溃与空白（v4.7.19 引入的严重问题）**：刷新页面 / 切换菜单时报 `TypeError: Cannot read properties of null (reading 'emitsOptions')` 与 `Cannot destructure property 'bum' of 'X' as it is null`，操作弹窗看不到内容，图库看不到分页。
  - 根因：MobileShell 此前用 naive-ui `n-drawer` 放导航与筛选面板，其内部 `VLazyTeleport` 在抽屉关闭时**不渲染内容 DOM**，导致 View 里 `<Teleport to="#mobile-filter-slot">` 的目标 `#mobile-filter-slot` 从无到有，触发 Teleport 内容 fallback 原位 + 组件复用/卸载竞态崩溃（Vue 访问空实例）。
  - 修复：`MobileShell.vue` 改为**自绘常驻面板**（`v-show` 控制显隐，`#mobile-filter-slot` 首帧即存在于 DOM），不再依赖 `n-drawer`/`VLazyTeleport`；菜单仍是共享 `NAV_ITEMS` + `RouterLink`；卸载时清理滚动锁定。
- **移动端分页器精简**（问题 5）：`Pager.vue` 在移动端改用 naive `simple` 模式（只显示「上/下页 + 当前/总数」），隐藏每页条数选择器、跳页输入框和「共 N 条」，居中单行显示，不再溢出或遮挡。

## v4.7.19

- **WebUI 更名「萌绘控制台」并全域换上 logo.png**（PC + 移动端 + 登录页 + 浏览器标题 + 插件页面列表）。
  - 网页标题 / 浏览器标签页标题统一为「萌绘控制台」：`index.html` `<title>`、`_page.json`、`metadata.yaml` pages title、旧版页面（`anima-console-vue-legacy`）同步更新；`App.vue` 新增路由守卫级 `document.title` 联动（切换页面时标签页显示「页面名 - 萌绘控制台」）。
  - logo：仓库根 `logo.png` 复制到 `webui-src/public/`（Vite 静态复制进产物 + 作 favicon），并生成 `favicon.png`/`favicon.svg`；PC 侧边栏品牌图标、移动端顶栏 logo、独立模式登录页 logo 全部改为 logo 图片（base64 内联 `src/assets/logo.ts`，规避 iframe 嵌套下相对路径解析问题）。新增 `webui-src/scripts/gen_logo_assets.ps1` 一键重新生成四类资源。
  - 注：`metadata.yaml` 版本号仍为 v4.7.18，如需发布请同步递增。

## v4.7.18

- **移动端 WebUI 布局重构（按 UA 渲染，不靠媒体查询）**。此前移动端沿用 PC 的固定高度外壳，内容区高度链塌缩导致固定头部以下看不到。
  - 新增 `composables/useDevice.ts`：按 UA 判断 `isMobile`（非媒体查询）。
  - 新增 `components/MobileShell.vue`：移动端外壳——顶部仅 logo + 标题 + 菜单开关（点开侧边抽屉导航）；内容区正常文档流滚动（`min-height:100dvh`，不再死高度）；右下角全局**可拖动悬浮按钮**（`FloatingActionButton.vue`），点击打开底部抽屉面板。
  - 新增 `components/FloatingActionButton.vue`：pointer 事件拖动、落右下角、点击触发面板。
  - `App.vue`：按 `isMobile` 切换 `MobileShell`（移动端）/ 原 PC 布局；删除原移动端 `@media` 侧边栏转顶栏样式（改由组件接管）。
  - 各 View 筛选/操作栏（图库 `toolbar`+刷新备份、LoRA 底模/分类筛选、工作流/LoRA 的新增刷新）用 `<Teleport to="#mobile-filter-slot" :disabled="!isMobile">` 收进悬浮面板：**PC 端常驻不变，移动端自动收进面板**（零业务逻辑改动）。
  - **修复移动端交互问题**：悬浮按钮点击无反应（拖动判定阈值 4px→10px，点击统一走浏览器原生 click 兜底，`FloatingActionButton.vue`）；侧边抽屉菜单顺序与 PC 不一致且部分菜单点击无效（抽屉菜单改为与 PC 共用的导航条目 `router/nav.ts` + `RouterLink` 渲染，移除无效路径）。

## v4.7.17

- **独立 WebUI 的 LoRA/工作流封面图改走文件直链（不再 base64）**。此前 `lora/image` 接口只对 LoRA 封面返回 base64 data URL，独立模式下也内联 base64，量大时卡顿。
  - `standalone_webui.py`：新增 `/lora/file?name=xxx`（及 `/workflow/file`）直链路由，带 token 鉴权 + 防目录穿越，直接返回 `lora_assets/` 下的封面文件字节。
  - `coverLazy.ts`：独立模式拼 `/lora/file` 直链（`<img>` 加载，带 token，不 base64）；内嵌页仍走 `apiGet("lora/image")` 取 base64（受 AstrBot 鉴权保护，`<img>` 直链会 401，只能用 base64）。
  - `bridge.ts`：导出 `standaloneToken()` 供封面直链复用。
  - 至此独立 WebUI 的缩略图、大图、LoRA/工作流封面均已走链接（无 base64）；内嵌页三类因鉴权限制仍用 base64。

## v4.7.16

- **修复：内嵌页（AstrBot 后台 iframe）大图直链报 401**。AstrBot 的 page API 路由受登录鉴权保护，`<img>` 加载图片不自动带凭证，相对直链 `./gallery/image?sha` 会 401。内嵌模式只能用 base64（架构限制，非将就）。
  - `ImageViewer.vue` `loadMain`：内嵌分支改回 `gallery/image?meta=1` 取原图 data_url（base64）给 `<img>`；独立服务仍走 `/img/{sha}` 原图直链（不缩放、不 base64）。两种模式彻底分开。
  - 内嵌 base64 大图后端默认缩到 1600px（主进程 `webui_api.gallery_image` 的 `view_size` 默认 1600），避免原图 3MB+ 转 base64 卡死。

## v4.7.15

- **修复：独立 WebUI 点开大图仍返回 base64 导致卡半天**。根因：独立服务 `_api_gallery` 的 `/gallery/image` 路由（与主进程 `webui_api.gallery_image` 是两套独立实现）在 `meta=1` 时仍调用 `_thumb_cached` 生成大图 base64，之前只修了主进程那套、漏了独立服务这套。
  - `standalone_webui.py` `/gallery/image`：`meta=1` 仅回元数据（`data_url: None`），不再生成 base64；非 meta 改为读字节 `web.Response` 返回原图（与主进程一致，绕开 FileResponse 的 500）。

## v4.7.14

- **修复：独立 WebUI 图库大图 `/img/{sha}` 返回 500 Internal Server Error**。v4.7.13 把大图从 `/img/{sha}/thumb` 改为 `/img/{sha}`（原图直返），但原图分支用的是 `web.FileResponse`，在部分环境（Windows 路径/文件锁/aiohttp 版本）下抛未捕获异常 → 裸 500。
  - `standalone_webui.py` `_handle_img`：原图直返改为**读字节 + `web.Response(body=raw)`**（与缩略分支一致），彻底绕开 `FileResponse` 的 500；同时给 `path_of` 调用加 try 包裹，异常时返回明确错误而非裸 500。
  - `webui_api.py` `gallery_image`：`meta=1&noimg=1` 仅回元数据，不再生成大图 base64（前端取元数据更快）。
  - `ImageViewer.vue` `loadMain`：大图按模式走直链——独立模式 `/img/{sha}`（原图），内嵌模式 `./gallery/image?sha`（原图 binary）；均不缩放、不 base64。

## v4.7.13

- **修复：图库查看大图被缩放/用 base64 传输的问题**。此前点开大图时：独立模式走 `/img/{sha}/thumb` 被后端当成 300px 缩略图；内嵌模式走 `gallery/image?meta=1` 把大图缩到 1600px 转 base64 返回，导致大图"变小"且加载慢。
  - `ImageViewer.vue` `loadMain`：大图一律走**原图直链**（不缩放、不 base64）——独立模式用 `/img/{sha}`（原图直链 + token），内嵌模式用同源相对直链 `./gallery/image?sha=...`；元数据改用 `noimg=1` 单独获取，不再触发后端生成大图 base64。
  - `webui_api.py` `gallery_image`：`meta=1` 分支支持 `noimg=1`，仅回元数据不生成 base64（保留不带 noimg 时的 base64 兜底，向后兼容）。

## v4.7.12

- **修复：所有 `template_list` 配置项报「找不到对应模板，请删除后重新添加」**。AstrBot 4.27.4 对 `template_list` 类型强制要求每个预设项含 `__template_key` 字段。此前仅 `draw_ratio` 补了 key，而 `comfyui_servers`/`loras`/`workflows` 仍缺，导致这些列表的已有项（升级前就配好的）在 WebUI 报「找不到对应模板」（新建项正常）。
  - `_conf_schema.json`：为全部 4 个 `template_list` 的 `templates.default.items` 补全 `__template_key` 字段声明，使新建项能正确对应模板。
  - `main.py`：新增初始化兜底——插件启动时自动扫描这 4 个列表，给缺 `__template_key` 的旧配置项生成一个并 `save_config()` 落盘。升级前的旧 servers/loras/workflows/比例预设无需手动删除重加，重启插件即自动修复。全程 try/except 包裹，失败仅 warning，不影响启动与出图。

## v4.7.11

- **修复：webui_api.py 第 1336 行 `def _thumb_data_url` 与 docstring 被拼接在同一行导致语法错误**。该缩进 bug 由 v4.7.9 新增 `_thumb_bytes` 时的替换操作引入，使整个 `webui_api.py` 无法导入，进而导致独立 WebUI、WebUI 路由、日志缓冲等所有依赖它的初始化全部失败（页面无法访问）。已拆分修复，模块恢复正常导入。

## v4.7.10

- **修复：_conf_schema.json 的 draw_ratio（template_list）缺少 `__template_key` 导致插件加载校验失败**。AstrBot 4.27.4 对 `template_list` 类型强制要求每个预设项含 `__template_key` 字段，缺省会校验不通过并导致插件加载失败（表现为独立 WebUI 整页无法访问）。已为 9 个尺寸比例预设补全 `__template_key`。

## v4.7.9

- **修复：指令绘图因提示词含换行而误进 LLM Agent**。`/绘图` 系指令的 regex 预匹配原用 `.+$` 无法跨换行，用户把提示词写成多行时整体匹配失败，handler 不触发、消息回流到 LLM Agent 走工具绘图（既多耗 LLM 又不被指令逻辑接管）。现 pattern 改为 `([\s\S]+)` 跨换行匹配，并在 `cmd_draw`/`cmd_draw_wf`/`cmd_img2img` 入口归一化换行。
- **优化：独立 WebUI 看图库大图不再缩放**。此前大图直链强制缩放到 1600 宽并经 base64 编解码往返（降质且慢）；现独立模式大图改走原图直链 `/img/<sha>`，后端返回原图二进制（浏览器原生缓存），保真且提速。

## v4.7.8

- **修复：指令绘图误按提示词内容切换工作流**。此前 `/draw`、`/绘图`、`/img2img` 在未显式指定工作流（`--wf` 或首 token 命中工作流名）时，`_resolve_workflow` 会调用 `_detect_style_from_prompt` 按提示词里的 `realistic`/`photorealistic` 等词自行切到真人工作流，既不尊重「指令 = 用默认工作流」的语义，又可能因此触发后续 LLM 路径。现新增 `explicit_default` 标志：指令未指定工作流时跳过提示词语义识别，固定使用全局风格优先级默认工作流；LLM/Agent/第三方调用仍保留按提示词语义智能选真人或动漫工作流的能力。

## v4.7.7

- **图库支持按标签精确筛选**：工具栏新增「按标签筛选」输入框，精确匹配图片标签，配合关键词/类型/收藏/NSFW 等组合检索；后端 search/count_search 增加 `tag` 参数并透传。
- **优化图片查看器标签样式**：标签增加悬停浮起与阴影过渡、关闭按钮高亮（红色 hover）、添加输入框圆角与聚焦描边，间距与排版更精致。

## v4.7.6

- **为全部 SQLite 存储开启 WAL 模式**（gallery.db / quota.db / oplog.db / token.db）：`PRAGMA journal_mode=WAL` + `PRAGMA synchronous=NORMAL`。降低写入锁等待与 fsync 开销，读写在出图/统计/日志等并发场景下更流畅，缓解卡顿。开启失败自动降级不影响使用。

## v4.7.5

- **修复：LoRA 触发词未自动追加到正向提示词**。此前启用 LoRA 只注入了模型节点却未把该 LoRA 的 `trigger_words` 写入 positive，导致出图效果偏离预期。现于启用 LoRA 后，自动将各启用 LoRA 配置的触发词（去重、仅追加缺失词）追加到正向提示词并重写节点。

## v4.7.4

- **工作流新增「放大模型」配置项**：可填「放大模型节点」（节点键名，如 14）与「放大模型名称」（模型文件名，如 4x-UltraSharp.pth）。两者都填时，出图前把该节点原本的放大模型替换为指定值；只填其一或不填则沿用工作流默认。仅替换工作流里已存在的放大模型节点（不注入新节点）。
- 工作流编辑表单（Vue 版与 Legacy 版）均已增加这两个输入框。

## v4.7.3

- **日志信息合并到【绘图·结束】**：文件大小/尺寸/NSFW置信度/sha256 等完整图片信息统一在 `【绘图·结束】` 打印，且 `【绘图·结束】` 置于 `【出图·成功】` 之后（无论成功还是拦截都能看到，之前拦截时看不到）。
- **【绘图·结束】拦截时特别说明拦截理由**：状态=拦截时追加「拦截理由：群聊NSFW护栏触发（置信度 xx）（检测依赖不可用，按最严策略拦截）」。
- **拦截提示引导私聊取图**：群聊被 NSFW 拦截时，提示「在私聊里用 /图库 取图 取到你最近生成的那张」。
- **/图库 取图 不带参数 = 取该用户最近生成的一张图**：私聊取自己、群聊只取自己；帮助文案同步更新。

## v4.7.2

- **修复出图日志尺寸显示 `Nonex1088`**：出图成功日志与 oplog 的尺寸改用真实像素 `_real_w/_real_h`（Pillow 读取），不再用请求维度的 `w`/`h`（图生图等场景为 None）。
- **出图成功日志新增 NSFW 置信度字段**：群聊检测显示具体分数，检测不可用显示 `(检测不可用)`，私聊显示 `（未检测）`。
- **出图成功日志新增文件大小友好展示**：按 B/KB/MB 自适应（如 `1.25 MB`）。

## v4.7.1

- **日志格式全面统一为中文方括号风格**：将零散的 `[init]`/`[取图]`/`[图库]`/`[绘图]`/`[出图]`/`[LoRA]`/`[token]`/`[llm_draw]` 等英文/混合前缀统一为 `【初始化】`/`【取图】`/`【图库】`/`【绘图·解析】`/`【出图·成功】`/`【LoRA】`/`【统计·token】`/`【工具·llm_draw】` 等 `【模块·事件】` 中文标题，便于阅读与 grep。
- **绘图链路中文标记**：`【绘图·开始】`/`【绘图·结束】`（带耗时）清晰标出每次绘图的起止；LLM 触发点改为 `【绘图·LLM①/②/③/④】`（改写Anima / 清理写实 / 翻译中文 / 提取工具参数），生产环境 grep `【绘图·LLM` 即可数清一次绘图经过几个 LLM。
- **绘图摘要改为多行展示**：`【绘图·摘要】` 每块信息（工作流 / 种子 / 正向提示词 / 负向提示词 / 启用LoRA）独立一行，并新增「种子」字段。
- **出图成功日志补全图片信息**：`【出图·成功】` 多行展示 user、用户昵称、工作流、种子、尺寸（宽x高）、耗时、出图时间、文件名、sha256，明确知道图发给了谁。
- **新增群聊 NSFW 护栏**：出图发送前对结果图做 NSFW 检测，仅群聊场景拦截（私聊放行）；检测不通过或检测依赖不可用一律拦截（最严策略），拦截时回复「这张图被标记为 NSFW，不能发到群里哦～ 已为你拦截」并记 `【NSFW】` 警告日志，`【绘图·结束】` 状态显示「拦截」。

## v4.7.0

- **补齐插件发布元信息（metadata.yaml）**：将占位的 `repo` 改为真实仓库 `https://github.com/windExplorer/astrbot-comfyui-anima`，修正 `author` 为 `windExplorer`，并补充 `author_url` / `category: AI 增强` / `tags` / `astrbot_version: >=4.22.0` / `support_platforms` / `short_desc`，使插件可在 AstrBot 插件市场正确登记与安装。
- **绘图日志优化**：原「最终工作流」会打印完整 ComfyUI workflow JSON，噪声极大；改为单行 `[绘图摘要]`，仅展示工作流名、正向/负向提示词、启用的 LoRA 及权重。
- **新增绘图 LLM 链路追踪**：`_do_draw` 入口生成 `trace_id`，在各 LLM 调用点打 `[DRAW-LLM]` 标记（scene=rewrite_anima / rewrite_real / translate），便于生产环境统计一次绘图实际经过几个 LLM。

## v4.6.19

- **修复 WebUI 版本号被构建脚本误带 `# 插件版本号` 注释**：`build_webui.ps1` 提取 `metadata.yaml` 的 `version` 时，正则未排除行尾注释，导致注入前端的版本常量变成 `v4.6.18 # 插件版本号`，顶栏显示异常。修正正则后仅注入纯版本号。

## v4.6.18

- **修复 WebUI 版本标签误显示「#插件版本号」**：`n-tag` 不支持 `title` 属性，原写法导致该文字被当普通 DOM 属性透传而异常显示。改为用 `n-tooltip` 包裹实现悬浮提示，标签内只显示版本号。

## v4.6.17

- **修复 LoRA 叠加 bug**：用 LLM 工具或 `/draw --名称` 指定 LoRA 画图时，原本会**整体替换**工作流自身预置的已启用 LoRA（导致工作流配方被清空，只画用户指定的那一个）。现改为**叠加**：在「工作流自带且已启用」的 LoRA 基础上追加用户请求的 LoRA（同名项用户权重覆盖自带权重，其余自带项保留）。即「动漫串」工作流自带的 5 个风格 LoRA 不再被一票否决。

## v4.6.16

- **WebUI 顶栏展示插件版本号**：在控制台右上角（刷新按钮旁）新增版本标签，版本号在构建时由 `build_webui.ps1` 从 `metadata.yaml` 自动注入（`webui-src/src/version.ts`，已加入 .gitignore），保证前端版本与发布版本一致。

## v4.6.15

- **修复工作流「默认 denoise」无法设为 -1 的问题**：denoise=-1 是「不注入、沿用工作流原始值」的语义值，但因浮点显示/钳制歧义难以稳定输入。改为数字框（范围 -1~1、精度 2）+ 显式「不注入（-1）」开关，勾选即稳定写入 -1，保存时自动强制 -1 并剔除临时开关字段。

## v4.6.14

- **修复 WebUI 工作流编辑弹窗的节点配置**：新增「CLIP 节点（lora_clip）」配置项（此前弹窗缺失该字段，完整模式 LoRA 的 CLIP 源无法在前端指定）；将原先误标的「LoRA 主模锚点」改名为更准确的「主模节点（lora_anchor）」，避免与 CLIP 概念混淆；顺带补上「默认 denoise」配置项。

## v4.6.13

- **图库召回限流（每次只发一张）**：`comfyui_gallery` 的 recall/search 模式命中多张时，现在只发送「最相关/最新」的一张，并提示总数 + 引导用户「加关键词缩小范围」或「回复其他编号选张」，避免一次性把所有「初音未来」都刷屏发出。

## v4.6.12

- **修复跨群取图搜不到的问题**：`comfyui_gallery` LLM 工具此前在群聊下按当前群 `session_id` 过滤，导致「把初音未来那张发我」这类语义召回应走 `search` 模式时被锁定到原群、跨群搜不到。改为 LLM 图库工具始终按用户(owner)隔离、跨会话召回（与 /图库 指令的「仅本群」视图区分），支持在任意群召回自己在别处存的图。

## v4.6.11

- **图库发图增加 NSFW 护栏**：打上 NSFW 标签的图片禁止发到群聊（私聊不受影响）。覆盖所有发图路径，包括 `/图库 send`、LLM 的 `recall/search/send` 以及跨群取图（如「把初音未来那张发我」）。群聊场景命中 NSFW 时拦截并提示「这张图被标记为 NSFW，不能发到群里哦～ 已为你拦截。」（置信度仅在数据库有记录时显示）。

## v4.6.10

- **`/图库 搜索` 增加分页**：搜索结果不再一次性拉取 20 条，改为与列表一致的分页（每页数量取 `gallery.page_size`，默认 5）。标题显示「第 x/y 页，共 N 张」，多页时提示「翻页：/图库 搜索 <关键词> <页码>」（最后一参为纯数字视为页码）。帮助文案同步补充。

## v4.6.9

- **图库表格「类型」列改名「工作流」**：该列实际显示的是出图使用的工作流名（如默认），表头此前写作「类型」与内容不符，现统一改为「工作流」。

## v4.6.8

- **修复 `/图库 搜索` 表格在管理员视图下列错位**：管理员搜索/列表/收藏时，行尾会追加「| 👤 用户名」作为第 4 列，此前的解析把中间列误当多余列合并，导致「类型列=时间、时间列=用户名」。现改为固定取最后 3 列为「类型/时间/用户」，其余列合并为描述，表格统一为 5 列（序号/描述/类型/时间/用户），普通用户用户列为空。

## v4.6.7

- **修复 `/图库 搜索` 表格列错位**：搜索结果带标签时，标签用 `|` 分隔会让整行变成 4 列，`_gallery_text_to_table` 只取前 3 列导致列错位（类型列=标签、时间列=工作流）。改为标签并入描述列（用空格分隔），保持「序号. 描述 | 工作流 | 时间」三列稳定结构。
- **加固表格解析 `_gallery_text_to_table`**：即使描述或其他字段意外带了 `|` 导致超过 3 列，也会自动把多余列并入描述列，不再列错位。
- **图库渲染模板 `assets/gallery_t2i.html` 增加背景图**：body 使用在线背景图（`cover` 等比铺满不拉伸）+ 粉色渐变叠加，正文卡片改为半透明白色以透出背景。

## v4.6.6

- **修复 `/图库 搜索` 列表表格化问题**：`_gallery_text_to_table` 的正则要求 `N.` 后至少一个空格，而搜索行是 `N.描述`（无空格），无法转表格。改为空格可选（`\s*`），搜索列表也能正确渲染为表格。

- **`/图库 找标签`（findbytag）结果表格化**：输出格式改为含 `|` 的表格兼容格式，并把 `source` 英文代码（gen/img2img/ref/user）映射为中文（文生图/图生图/参考图/用户图），与列表风格一致。

- **新增绘图帮助静态图 `assets/draw_help.png`**：`/绘图帮助`（及别名画图帮助/作图帮助/绘图说明/画图说明）优先发送静态帮助图，失败回退文字。
  - 背景使用参考图（白蓝羽翼猫耳少女），60% 半透明卡片承载内容，logo 标题栏 + 页脚。
  - 区分「AI 对话画图」（直接说，私聊直接说、群聊需 @小叽）与「指令画图」（以 `/` 开头）。
  - 图库相关指引为「请用 /图库帮助 查看」。

## v4.6.5

- **修复图库列表表格「时间」列显示为字面量 `tm` 的问题**：`_gallery_text_to_table` 构造表格行时 f-string 中 `tm` 漏写 `{}`（写成字面字符串 `tm`），应写 `{tm}` 变量。现修正为 `{tm}`，时间列正确显示每行的时间值。

## v4.6.4

- **`/图库 列表` 渲染走 AstrBot 参考文本转图片服务，但用自定义大字号模板 + 高清晰度**：
  - 用 `self.html_render` 传自定义 HTML 模板（`assets/gallery_t2i.html`），`quality` 提到 90（参考默认仅 40），解决参考默认渲染字小发虚的问题。
  - 模板固定 960px 宽、正文 30px、行高 1.8、加粗；头部为自定义在线头像 + "小叽"标题 + 角色口吻个性签名（通用模板，不含插件专属内容）。
  - 列表/搜索/收藏文本中 `N. 描述 | 类型 | 时间` 行自动转成 Markdown 表格（`_gallery_text_to_table`），渲染为 HTML `<table>`（粉渐变表头、条纹行）。
  - 兜底顺序：自定义模板渲染 → 参考默认模板（`text_to_image`）→ Pillow → 文字。

- **恢复 `assets/gallery_help.png` 帮助图为 v4.6.1 版本**（解决 v4.6.2 重做时丢失背景的问题）。

## v4.6.3

- **修复 `/图库 搜索` 指令报错**：`cmd_gallery` 的 search 分支缺少 `desc = self._gallery_desc(r, 10)` 定义，搜索时触发 `cannot access local variable 'desc'`。已补上该定义，与 列表/收藏列表 分支保持一致。

## v4.6.2

- **图库会话隔离策略调整**：群聊仅展示该群生成的图（本群可见），私聊可跨会话查看所有会话的图。
  - 新增 `_is_private_event(event)` 辅助判断（优先 `get_group_id()`，兜底看 `session_id`）。
  - `cmd_gallery` 的 `session_scope`：私聊 → 跨会话（`None`），群聊 → 本群（`event.session_id`）。
  - `comfyui_gallery` LLM 工具召回/发送逻辑同步；管理员「全部」子命令仍强制跨会话。
  - 帮助文字与 `assets/gallery_help.png` 帮助图文案同步更新（"群聊仅本群，私聊看所有"）。

## v4.6.1

- **WebUI 大图查看器新增「标签」展示与编辑**：
  - 大图右侧信息栏新增「标签」行，标签用 `NTag` 组件展示（按标签名稳定随机配色、可关闭删除）。
  - 内置输入框回车即可添加标签，复用 `/gallery/tags` 接口（新增 `action` 参数，`add`/`del` 分别对应打标/删标）；`standalone_webui.py` 同步支持。
  - `source=user` 的标签文案「用户收藏」统一为「用户图」。

- **图库列表缩略图清晰度提升**：
  - WebUI 图库列表缩略图尺寸 240 → 480px（2x 高清，网格卡片放大不再发糊）。
  - 后端 `_thumb_data_url` 的 JPEG 缩略图质量提到 88（原默认 75），文字/边缘更锐利。

- **`/图库 列表` 渲染图文字加大变清晰**：
  - render 模式改为优先用本插件 Pillow 渲染（2x 超采样 + 大字号），AstrBot 参考 t2i 服务降为兜底。
  - `_render_gallery_text_pillow` 默认字号 22 → 32，解决参考模板字小发虚问题。

- **`/图库 帮助` 改为发送静态帮助图**：
  - 新增 `assets/gallery_help.png`（随插件打包，零渲染开销），触发帮助指令直接发图，失败回退文字帮助。
  - 帮助图使用 `UI参考图/28C52ED...webp` 作背景，60% 半透明白色卡片承载内容，顶部为圆形 logo + 标题栏。
  - `build_zip.ps1` includeList 新增 `assets` 目录，静态资源随插件发布。

## v4.6.0

- **图库默认按会话隔离（私聊/群聊互不串看）**：
  - 现象：之前 `/图库 列表`、`收藏列表` 无论在哪里都能看到所有会话的出图记录，私聊里能看到别人群聊画的图。
  - 改动：`cmd_gallery` 的 `列表`/`搜索`/`收藏列表` 默认 `session_scope = event.session_id`（私聊只看该私聊、群聊只看该群），仅 `/图库 全部 <子命令>`（管理员）才放宽到所有会话。`comfyui_gallery` LLM 工具的召回/检索同样默认当前会话。
  - `_conf_schema.json` 的 `cross_session` 配置项标注「已弃用」（保留字段不再生效）。

- **图库 render 模式下列表/收藏列表不换行修复**：
  - 现象：`display_mode: render` 时，图库列表/收藏列表的多条记录挤成一行。
  - 根因：AStrBot 的 t2i 模板把文本当 Markdown 渲染（`{{ text | safe }}` 注入后 marked 解析），单个 `\n` 是软换行不生效。
  - 修复：`_send_display` 的 render 分支把 `\n` 替换为 `<br>\n`，marked 正确渲染换行。text 模式与 Pillow 兜底本就正常，未改动。

- **前端「收藏」标签文案修正**：
  - 现象：用户引用一张图做图生图后，图库里多出的原图显示「收藏」标签，易误解。
  - 根因：`source=user`（用户引用的原图）在前端被硬编码映射成文案「收藏」，与真正打星收藏（starred）混淆。
  - 修复：`GalleryView.vue` 与 `ImageViewer.vue` 把 `source=user` 的标签文案统一改为「用户图」。

- **WebUI 大图信息栏补充「标签」展示**：
  - 现象：大图查看器右侧信息栏缺少标签（tags）展示。
  - 修复：`ImageViewer.vue` 的 `ViewerImage` 接口新增 `tags` 字段，信息面板在「类型」后新增「标签」行（多条顿号分隔）。后端 `gallery/image` 的 meta 本就返回 `tags`，无需改后端。

- **图库帮助文案清理**：
  - 普通用户 `/图库 帮助` 不再展示管理员专属条目（`统计`/`重扫`/`重扫状态`/`全部`），仅保留注释并在 README「管理员专属」小节说明。
  - 帮助与各类回执（取图/打标签/收藏/公开/私有，含 LLM 工具 `comfyui_gallery`）中面向用户的 `sha` 字样移除，统一只以序号操作，避免暴露内部寻址。

## v4.5.20

- **修复独立 WebUI 服务下「限额页用户列表/用量不显示」**：
  - 现象：用 `standalone_webui.py` 起的独立服务打开限额页时，页面能打开，但用户表格为空、用量列全 0/空白，全局限额配置也空白。AstrBot 内嵌页正常。
  - 根因：前端 `load()` 期望 `/quota/users` 返回 `{ global, users }` 结构（AstrBot 内嵌路由 `quota_users` 正是如此）。但 **standalone 的 `/quota/users` 直接 `return _ok(q.list_users())`，返回的是用户数组本身**，没有 `global` 字段。前端解包 `data.global`（undefined→全局配置空）、`data.users`（undefined→空列表），于是表格空白。
  - 修复：`standalone_webui.py` 的 `/quota/users` 改为返回 `{ "global": self.plugin._draw_limit_cfg(), "users": q.list_users() }`，与内嵌模式结构一致。前端无需改动（两环境共享同一套解包逻辑）。
  - 验证：puppeteer 实测 standalone 路径，修复前返回裸数组时确实复现「0 用户」，修复后用户列表与用量正常显示。

## v4.5.19

- **修复图库大图查看器不受「NSFW 模糊」全局开关控制**：
  - 现象：在图库页把「NSFW 模糊」开关关掉后，列表缩略图正常变清晰，但点击打开**大图查看器**时 NSFW 图仍然模糊。
  - 根因：`ImageViewer.vue` 的 `mainBlurred` 只依据 `item.nsfw` 与单图 `nsfw_blur` 字段，**完全没读取图库页的全局模糊开关 `nsfwBlurGlobal`**，因此大图始终按「NSFW 默认模糊」显示，与列表行为不一致。
  - 修复：给 `ImageViewer` 新增 `blurGlobal` prop（默认 true），`mainBlurred` 计算逻辑对齐列表的 `isNsfwBlurred`——非 NSFW 不模糊；单图 `nsfw_blur=0` 强制不模糊、`=1` 强制模糊（均覆盖全局）；`nsfw_blur` 未设置时**跟随全局开关**（关→不模糊）。`GalleryView` 调用处传入 `:blur-global="nsfwBlurGlobal"`。出图记录页（LogsView）不传该 prop，保持默认模糊，符合日志场景。
  - 重新构建前端产物 `pages/anima-console-vue/`（0 错误）。

## v4.5.18

- **修复新版 WebUI 配置页「开关点击无反应（状态不切换），但保存按钮亮」**：
  - 现象：上一版（v4.5.17）修复了报错，但顶层标量 bool 配置项（如 `enable_llm_tools` 等 6 个）点了开关**状态不切换**，只是「保存配置」按钮亮起；object 内的 bool（如 `gallery.enabled`）正常。
  - 根因：`ConfigView.vue` 用 `:key="key"` 给 `ConfigSection` 传字段名，但 Vue 的 `:key` 是**特殊内置属性，不进入 props**。`ConfigSection` 的 `defineProps` 里定义了 `key`，实际 `props.key` 永远 `undefined`。`emitScalar` 用 `props.key`（undefined）向上 emit → `config[undefined]=v`，真正要更新的配置项没被改到，所以开关视觉状态不跟随。
  - 修复：新增普通 prop `fieldKey` 取代 `key`（`ConfigView.vue` 传 `:field-key="key"`，`ConfigSection.vue` 内部 `sectionTitle` / `emitScalar` / 模板全部改用 `fieldKey`），去掉调试 `console.log`。object 内 bool 走 `updateNested(fk)`（fk 是 v-for 变量有值）本就正常，无需改动。
  - 验证：puppeteer 实测 23 个开关全部 `changed=true`（含之前不切换的 6 个顶层标量 bool）。
  - 重新构建前端产物 `pages/anima-console-vue/`（0 错误）。

## v4.5.17

- **修复新版 WebUI 配置页「开关点了没反应 + 报错 Cannot create property on boolean」**：
  - 现象：新版控制台（anima-console-vue，含 AstrBot 内嵌页与独立服务）的配置页，部分开关点击无反应，控制台报 `TypeError: Cannot create property 'undefined' on boolean 'false'`；旧版页面正常。
  - 根因：`ConfigSection.vue` 的标量字段（bool/string/number）更新时调 `emitChange(key, v)`，直接执行 `props.value[key] = v`。但标量字段的 `props.value` 是布尔/数字/字符串（如 bool 的 `false`），不是对象，对其写属性即抛 `Cannot create property ... on boolean 'false'`。
  - 修复：标量字段改为 `emitScalar(v)`，将 `(key, value)` 向上 emit（新增 `update-scalar` 事件）；`ConfigView.vue` 监听并写入 reactive 的 `config[key]`（对象可写）。object / template_list 子字段路径本就有对象保护，不受影响。
  - 重新构建前端产物 `pages/anima-console-vue/`（2855 modules，0 错误）。

## v4.5.16

- **修复 `_send` 发送失败导致整个出图流程中断**：
  - 现象：AI 对话画图时报 `aiocqhttp.exceptions.ApiNotAvailable`（底层 `send_private_msg` API 不可用，协议端掉线/重连/风控），异常沿 `_do_draw` 冒泡，导致 `_do_draw` 在发「排队提示」那一步中断，**后面的等待出图、发送图片都没执行**（图没发出来）。
  - 根因：`_send` 是裸 `await event.send(...)`，无容错；底层 API 暂时不可用即抛异常，中断调用方（`_do_draw`）后续流程。
  - 修复：`_send` 内部 try/except 包裹发送，失败只记 warning，**不抛异常、不中断主流程**。这样排队提示/报告等辅助文本发送失败时，出图仍能正常完成并发出。
  - 说明：`_send` 发送的都是辅助性提示（排队提示、小报告等），非关键图；发图失败仍会如实反映（不静默），仅对辅助文本做容错。

## v4.5.15

- **修正内置「尺寸比例」：符合 Anima 底模真实规格，适配 8G 显存**：
  - 联网核实 Anima 底模：20 亿参数动漫专属文生图模型（原生 1024 底模，非 SD1.5），Qwen Text Encoder + 分离式 UNET/CLIP/VAE；参考推荐分辨率 `1024×1024` / `1024×1536` / `896×1152`；**硬性要求宽高为 16 的倍数**；显存 <16G 建议降到约 1MP。
  - 修正：v4.5.14 内置的非方形尺寸中存在**非 16 倍数**（683 / 439 等），不符合 Anima 要求；且长边 1024 偏保守。
  - 新内置档（8G 显存适用，长边 1152，全部 16 倍数）：方形 1024×1024；竖版 3:4=864×1152、2:3=768×1152、9:16=640×1152；横版 4:3=1152×864、3:2=1152×768、16:9=1152×640；长图 1:2=576×1152；超宽 21:9=1152×496。
  - `draw_ratio` 配置 hint 补充说明：Anima 要求 16 倍数、8G 显存建议长边 ≤1152、参考上限 1536 需 16G+ 显存。

## v4.5.14

- **新增全局「尺寸比例」配置（`draw_ratio`），所有工作流通用**：
  - 当用户说「竖版 / 横版 / 方形 / 9:16 / 16:9」等比例词、且**没有明确指定宽高**时，按命中比例预设的尺寸出图。
  - 优先级：用户显式 `--w/--h` 或 LLM 的 width/height > 比例触发（全局配置）> 工作流默认尺寸。
  - 内置 9 组常见比例（方形 1:1、竖版 3:4/2:3/9:16、横版 4:3/3:2/16:9、长图 1:2、超宽 21:9），可在 WebUI 配置里增删改（template_list，仿 LoRA 库），每项含触发关键词 / 宽 / 高 / 启用开关。
  - 实现：`_do_draw` 在宽高注入前，基于**用户原始提示词**检测比例关键词（备份 `_ratio_src`，避免被动漫翻译改写影响）；命中则用配置尺寸。
  - 附带：新增 `_resolve_ratio_size` 及单元测试 `test_ratio_size`。

## v4.5.13

- **角色/作品标签处理顺序：先找角色 LoRA，没有再调 danbooru MCP；用角色 tag 不加外观描写**：
  - 场景：用户提到具体角色（如「初音未来」）时，模型可能①不查角色 LoRA 直接用标签②或即便有 LoRA 仍叠加外观标签（发色/瞳色/服装）导致与角色原设定冲突画错。
  - 修复：`comfyui_draw` 工具描述与 `skills/comfyui-draw/SKILL.md` 同步新增「角色/作品的处理顺序」：
    1. 先调 `comfyui_loras`（category=角色）查匹配角色 LoRA，有则填 `loras` 且不再用 danbooru 重复描述外形；
    2. 没有匹配角色 LoRA 才调 danbooru MCP 查角色 tag + 作品 tag；
    3. **角色 tag + 作品 tag 已锁定角色全部设定，禁止再叠加外观标签**（blue_hair/long_hair/white_dress 等），仅当用户额外明确要求改变外观才加；
    4. 无 LoRA 也无 MCP 时退回模型自带知识；泛化人物不受此约束。
  - 说明：SKILL.md 补上了此前缺失的「danbooru MCP 优先」提示，与工具描述保持一致。

## v4.5.12

- **强化 `count` 数量规则的 LLM 工具描述，杜绝「只发一张却被画成 3 张」**：
  - 现象：用户明确说「只发一张」，LLM 仍传 `count=3`（把"换个角度/再来"等语义词误判为多张请求），需用户再次提醒才改回 1 张。
  - 修复：`comfyui_draw` / `comfyui_img2img` 的 `count` 参数描述重构为「用户明确数量是最高优先级」——说"一张/只发一张/就一张/单张"→ 必须 count=1；说具体数字 → 传对应 N；"换个角度/再画一下/重来/再来"等语义词【不自动代表多张】，默认 1 张，仅当用户明确表达多张（"来几张/一些/多画几张"）才传 3。
  - 说明：这是 LLM 语义理解问题，工具描述强化后靠 LLM 遵循；若仍不遵守，可在插件侧做硬性数量强制（如检测到"只发一张"类强约束时强制 count=1）。

## v4.5.11

- **AI 对话「来 N 张」画完后不再哑火，LLM 会用一句话收尾**：
  - 现象：v4.5.8 为根治死循环把 `comfyui_draw`/`comfyui_img2img` 发图后改为 `return None`，AstrBot 直接置 DONE 结束 Agent Loop，导致「图发完 LLM 就不说话了」，体验突兀。
  - 修复：两个工具发图后改为返回一句「收尾指令」文本，明确告知 LLM「本次生图任务已全部完成、所有图片已发送、请一句话自然收尾，绝对不要再次调用画图工具、不要重复生图」，让 LLM 生成自然的收尾话。
  - 防死循环：返回文本会被 AstrBot 喂回 LLM，故文本极明确宣告「任务已完成、禁止重复生图」；同时外层仍有 4 秒连续调用拦截 + 同参（prompt+seed）去重 + 出图预算兜底。若管理员场景再次出现 LLM 不听话连画，需另行加固。

## v4.5.10

- **AI 对话「来 N 张」改为「边画边发」**（`comfyui_draw` / `comfyui_img2img` 原生调用）：
  - 此前：先把 N 张全部串行画完（如 3×15s 等待），再一次性连续 `event.send`，用户看到的是「等很久 → 突然连发 3 张」。
  - 现在：每张图一出来就立即 `event.send`，用户逐张收到（第 1 张 15s 到、第 2 张 30s 到、第 3 张 45s 到），感知更自然。
  - 说明：`return None` 仍在所有图画完后执行，Agent Loop 在整轮 tool 调用结束前不会中断，死循环根治不受影响。
  - 伴侣插件（`source=SOURCE_COMPANION_PLUGIN`）行为不变：仍收集全部图片路径后统一返回 JSON，由伴侣自行发图。

## v4.5.9

- **回退 v4.5.8 的「同 seed 去重」，不再拦截固定角色同 seed 重画**：
  - 原因：v4.5.8 加入了「同 seed 5 分钟窗口重复即拦」，但**同一种子正是用户用来固定角色形象的合法需求**（换姿势/场景时用同 seed + 改 prompt），该去重会误伤。
  - 修复：移除该 seed 去重。死循环的根治**仅靠 `return None`**（v4.5.8 已实现）——`comfyui_draw`/`comfyui_img2img` 发图后返回 None，AstrBot 即置 `DONE` 终止 Agent Loop，LLM 无法再自主连画。
  - 保留不受误伤的防护：4 秒内同会话连续调用收尾（时间窗口，不看 seed）、「完全相同的 prompt+seed」精确去重（你改 prompt 就不会触发）、出图预算（管理员豁免）。
  - 结论：**同 seed 固定角色不受影响**；死循环由 return None 从根源终止。

## v4.5.8

- **根治 AI 对话画图死循环（LLM 反复自动调画图工具，几分钟连发十几张）**：
  - 场景：用户说一句「锚点又忘了吗，重来」，LLM agent 反复自动调用 `comfyui_draw`/`comfyui_img2img`，同 seed、prompt 略作微调，无限发图。
  - 根因：`comfyui_draw`/`comfyui_img2img` 工具发图后**返回一段文本**给 LLM。AstrBot 的 `tool_loop_agent_runner` 会把工具返回值喂回 LLM，LLM 可继续决定调用画图工具 → 「画完→再调→再画」死循环。而若工具返回 `None`，AstrBot 会把状态置 `DONE` 并**立即结束 Agent Loop**（`tool_loop_agent_runner.py` ~L1199），循环被强制终止。
  - 修复：两个工具发图后改为 `return None`（不再返回文本）。图片已由插件 `event.send` 发出；AstrBot 收到 None 即终止循环，并追加「tool 已直接发图」给 LLM 做一句话收尾。
  - 附带：死循环去重加固为「同一会话 5 分钟窗口内相同 seed 出现 ≥2 次即拦截」（此前仅精确匹配 prompt+seed，LLM 微调 prompt 即可绕过）。
  - 说明：LLM 画完图不再能自主连续补画；需要改图/加图时用户须在下一条消息明确要求。

## v4.5.7

- **修复 NSFW 阈值调整后不生效（仍用旧阈值判定）**：
  - 根因：`ImageStore` 构造时把 `gallery` 配置当作**快照**缓存（`self.cfg`），图库 NSFW 检测/重扫用 `self.cfg` 的旧阈值，改配置后**需重启插件才生效**。用户将阈值调为 0.8 后重扫，P(nsfw)=0.7 的图仍被判 NSFW（实际用的是旧阈值 0.5，0.7>=0.5=true）。
  - 修复：
    - `ImageStore` 新增可选 `cfg_provider` 回调，`_nsfw_cfg()` 优先实时读取最新配置，未提供时回退快照。
    - `main.py` 构造 `ImageStore` 时传入 `cfg_provider=lambda: self.config.get("gallery", {})`。
    - `/涩图检测` 指令改用与图库一致的实时阈值来源（`gallery._nsfw_threshold()`）。
  - 效果：调整 `gallery.nsfw.threshold` 保存后**即时生效**（无需重启），图库重扫与涩图检测用同一实时阈值。

## v4.5.6

- **涩图检测结果恢复显示置信度百分比**：
  - 现象：安全图片的结果（`✅ 安全`）此前不显示百分比，只有涩涩/擦边才显示。
  - 修复：所有判定分支都带上百分比——`🔞 涩涩内容（可能性约 x%）`、`⚠️ 有点擦边（可能性约 x%）`、`✅ 安全（可能性很低，约 x%）`。

## v4.5.5

- **涩图检测不再阻塞画图**：
  - 根因：`cmd_nsfw` 指令在 AstrBot 事件循环里**同步**调用 `NSFWDetector.detect()`（onnxruntime CPU 推理，单张可达数百毫秒~1 秒+），会阻塞整个事件循环，影响画图任务/其他指令排队。
  - 修复：检测循环改为 `asyncio.to_thread` 丢到线程池并行执行，多张图也并行，事件循环不被卡住，画图等其他事件不受影响。
  - 检测中提示「⏳ 检测中，请稍候…」保留。

## v4.5.4

- **修复独立 WebUI 图库部分接口 Not Found**：
  - 独立服务 `standalone_webui.py` 的 `/api/gallery/*` 缺少 `check_nsfw`、`set_nsfw`、`set_blur` 三个接口（此前仅内嵌页有），导致独立环境报 `Not Found: /gallery/check_nsfw` / `/gallery/set_nsfw`。
  - 补齐：`/gallery/check_nsfw`（单图检测，GET）、`/gallery/set_nsfw`（人工标记/取消 NSFW，POST）、`/gallery/set_blur`（单图模糊覆盖，POST），返回结构与内嵌页一致，并写入操作日志。
  - 至此独立服务 `/api/gallery/*` 与内嵌页接口全集对齐。

## v4.5.3

- **新增图库一键全量重新检测（调整 NSFW 阈值后刷新旧图标记）**：
  - 场景：调整 `gallery.nsfw.threshold` 后，旧图仍是旧阈值的结果，需要重扫。
  - 指令：`/图库 重扫`（管理员）触发全量重扫（用当前阈值重扫所有图，后台执行）；`/图库 重扫状态` 查看进度。`/图库` 帮助新增说明。
  - WebUI：图库页工具条新增「重新检测」按钮（带确认弹窗），触发全量重扫（only=0）；原「一键检测」仍只扫未检测图。后端接口复用已有 `gallery/scan_nsfw`（独立服务亦已接入）。
  - `image_store.scan_nsfw_progress` 增加未初始化状态兜底，避免从未扫描时查询报错。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2855 模块，0 错误）。

## v4.5.2

- **涩图检测指令体验优化**：
  - 指令发出后立即返回「⏳ 检测中，请稍候…」提示。
  - 单张图返回**简单结论**（不再用列表、不展示阈值）：`🔞 涩涩内容（可能性约 86%）` / `✅ 安全（涩涩内容可能性很低）` / 擦边警告。
  - 置信度改**通俗叫法**「可能性约 x%」替代专业术语「P(nsfw) 置信度 / 阈值」；多张图保留列表但同样用通俗话术。
  - 帮助指令（`/绘图帮助`/`/drawhelp`）与 README 新增涩图检测说明（含全部别名与依赖提示）。

## v4.5.1

- **修复右上角主题切换按钮无效**：
  - 根因：`App.vue` 的主题开关 `n-switch` 同时绑定了 `v-model:value="isDark"` 与 `@update:value="toggleDark"`，二者叠加——`v-model` 更新 `isDark`，`toggleDark` 又翻转一次，主题「切了又切回」，表现为点不了。
  - 修复：移除 `@update:value="toggleDark"`，仅保留 `v-model:value="isDark"`（`watch(isDark)` 自动同步 `<html>` 主题与 CSS 变量）。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2855 模块，0 错误）。

## v4.5.0

- **版本进位**：按约定（小版本 Z 超 10 进位），自 v4.4.50 后中间版本进位为 v4.5.0，后续从 4.5.x 继续，Z 到 .11 再进位到 4.6.0。
- 本版本内容即 v4.4.50 的改动（图库图片直链加载，替代 base64），详见下方 v4.4.50 条目。

## v4.4.50

- **独立 WebUI 图库图片改为直链加载（替代 base64），大幅提升加载速度与内存占用**：
  - 背景：此前图库缩略图/大图均通过 `apiGet("gallery/thumb")` 返回 base64 data URL 内联，体积 +33%、无法走浏览器缓存、图库多图时慢且占内存。用户正是因此弃用 AstrBot 内嵌页（其 base64 更慢）才做独立 WebUI。
  - 后端：`standalone_webui.py` 新增图库图片直链端点 `GET /img/{sha}` 与 `/img/{sha}/thumb`（支持 `?size=` 缩略、带 token 鉴权、返回原始/缩略图片二进制 + 长缓存头）。`<img>` 直接加载 + 浏览器缓存，避免 base64 内联。
  - 前端：`bridge.ts` 新增 `standaloneImgUrl(sha, size)`（拼 token 生成直链）；`fetchThumb` 独立模式下直接返回直链 URL（内嵌页仍走 base64）。`ImageViewer.vue` 大图/参考图独立模式改用直链。图库网格、日志缩略图自动受益。
  - 说明：LoRA 封面仍走 base64（小图、量级小，影响有限）；如需也改直链可再迭代。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2855 模块，0 错误）。

## v4.4.49

- **修复登录成功后不跳转（停留在口令页）**：
  - 根因：`LoginView` 登录成功用 `window.location.reload()`，reload 后 URL 仍是 `#/login`，路由守卫对 `login` 放行 → 一直停在口令页。
  - 修复：登录成功改为 `authState='authed'` + `router.replace(来源页或 /config)`，无需 reload 直接进入控制台；口令已存 localStorage，后续请求自动携带。来源页由守卫跳转时携带的 `?redirect=` 提供。
  - 至此独立 WebUI 完整认证链路闭环：访问任意页 → 守卫探测(ping 401) → 跳 `/#/login`(全屏无侧边栏) → 输口令 → 跳回控制台。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2855 模块，0 错误）。

## v4.4.48

- **修复独立 WebUI 不跳转登录页 + 登录页仍显示侧边栏**：
  - **根因 1（不跳转）**：后端 `/api/ping` 直接注册到 `_handle_ping`，**未经过 `_authed` token 鉴权**，始终返回 200。前端路由守卫用 ping 探测认证状态 → 误判「已认证」→ 放行控制台；而控制台其他 API 才返回 401，导致「接口 401 但页面在控制台、不跳登录页」。
  - 修复：`_handle_ping` 增加 token 鉴权（未带有效 token 返回 401）。前端守卫探测到 401 → `unauthed` → 强制跳转 `/#/login`。
  - **根因 2（登录页有侧边栏）**：`App.vue` 是布局组件（含侧边栏/顶栏），登录页渲染在 `<router-view>` 内但仍带布局。
  - 修复：`App.vue` 当 `route.name === 'login'` 时**只渲染 `<router-view>`**（不含侧边栏/顶栏），登录页为独立全屏页面。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2855 模块，0 错误）。

## v4.4.47

- **独立 WebUI 改为真正的 `/login` 口令登录页路由**（替代依赖自动探测的方案）：
  - 背景：此前登录页由 `App.vue` 依据 `authState` 在根路径渲染，自动跳转不可靠（部分环境未识别为独立模式），且无独立 URL 可手动访问。
  - 新增 `LoginView.vue`：口令登录页独立组件（居中卡片 + 口令输入 + 确认，支持深色/移动端）。
  - `router/index.ts` 新增 `/login` 路由（`/#/login`），并加**认证守卫**：独立模式下未认证的路由一律强制跳转 `/#/login`；登录页放行；内嵌页（AstrBot）不做独立口令校验直接放行。
  - 新增 `composables/auth.ts`：全局 `authState`（checking/unauthed/authed）+ `checkStandaloneAuth()` + `submitToken()`，供路由守卫与登录页共用。
  - `App.vue` 移除内联登录页与认证逻辑，只负责控制台布局。
  - 独立服务认证链：访问任意页面 → 守卫探测 → 401 则跳转 `/#/login` → 输口令成功 → reload 进入控制台。也可手动访问 `http://IP:端口/#/login` 验证登录页。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2855 模块，0 错误）。

## v4.4.46

- **独立 WebUI 支持 `?login=1` 强制口令登录页（调试/验证用）**：
  - 在 URL 后加 `?login=1`（如 `http://IP:端口/?login=1`）时，前端无条件显示口令登录页，不经过自动探测。
  - 用于排查「自动跳转登录页不生效」问题：先强刷加载最新前端，再访问 `/?login=1` 手动确认登录页存在；随后反馈「正常访问首页仍不跳登录页」时，多半是浏览器缓存旧 JS 或后端 token 未配置。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2851 模块，0 错误）。

## v4.4.45

- **NSFW 检测指令增加更多别名**：`涩图检测`、`色图检测`、`色色检测`、`瑟瑟检测`、`瑟图检测`（保留 `涩涩检测`、`nsfw`、`NSFW`、`nsfw检测图片`）。引用图片后发送任一别名即可检测。

## v4.4.44

- **修复独立 WebUI 口令登录页仍不出现（独立模式判定不可靠）**：
  - 现象：接口已正确返回 401「未授权」，但前端始终不跳转到口令登录页。
  - 根因：前端 `isStandaloneMode()` 依赖「无 AstrBot 桥接」的间接判断，在部分环境（如页面加载时序/跨源访问 parent 异常）下返回 false，导致 `App.vue` 走 `authState='authed'`，**根本没触发认证探测**。
  - 修复：
    - `standalone_webui.py`：`_handle_index` 在返回 `index.html` 时注入 `<script>window.__ANIMA_STANDALONE__=true;</script>` 标记（仅独立服务会注入，AstrBot 内嵌页不会）。
    - 前端 `bridge.ts`：`isStandaloneMode()` **优先检查 `window.__ANIMA_STANDALONE__`**，存在即 100% 判定为独立模式 → 触发认证探测 → 401 时显示口令登录页。兜底逻辑保留。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2851 模块，0 错误）。

## v4.4.43

- **修复 WebUI 配置页嵌套对象显示为 `[object Object]`**：
  - 现象：配置页里 `gallery` 配置块下的嵌套对象（如 `gallery.nsfw`）渲染成 `[object Object]`，导致无法在 WebUI 里配置 `gallery.nsfw.threshold`（NSFW 判定阈值）等子项。
  - 根因：`ConfigField.vue` 未处理 `type: "object"` 字段，落到通用 `n-input` 分支，把对象 `String()` 成 `[object Object]`。
  - 修复：`ConfigField.vue` 新增 `object` 类型递归渲染——子字段用虚线分组面板展示，任一层子字段变更时向上拼出完整新对象并 emit，支持任意层级的嵌套对象（如 gallery → nsfw → threshold）。
  - 效果：WebUI 配置页可正常编辑 `gallery.nsfw.threshold`（判定阈值）等嵌套配置项。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2851 模块，0 错误）。

## v4.4.42

- **新增图片 NSFW 检测指令**：
  - 指令 `/nsfw检测`（别名 `/nsfw`、`/涩涩检测`、`/NSFW`）：引用或附带图片后发送，返回每张图的 NSFW 判断与置信度（P(nsfw) 百分比）及当前判定阈值。
  - `/nsfw检测 阈值`：查看当前判定阈值与说明。
  - 置信度与判定关系：模型输出 P(nsfw)（0~1）为「色情内容」置信度，`score >= 阈值(默认0.5)` 即标记 NSFW。泳装/紧身/露肤等场景因与训练样本特征相似，可能给出较高置信度被误判；可调高 `gallery.nsfw.threshold`（如 0.7）降低误报。
  - 依赖缺失（onnxruntime / opennsfw-onnx）时返回「检测不可用」提示，不阻塞。
  - 检测复用图库 NSFW 检测器（`get_detector`），阈值与图库配置一致。

## v4.4.41

- **WebUI 添加站点图标 favicon**：
  - 新增 `favicon.ico`（仓库根目录），复制到 `webui-src/public/`，Vite 构建时复制到产物 `pages/anima-console-vue/favicon.ico`。
  - `index.html` 的 `<head>` 添加 `<link rel="icon" href="/favicon.ico" />`，浏览器标签页/收藏夹显示该图标。
  - 独立 WebUI 与 AstrBot 内嵌页均生效（静态服务会正常返回 `/favicon.ico`，不再走 204 兜底）。
  - 构建产物 `pages/anima-console-vue/` 已重新生成（2851 模块，0 错误），含 `favicon.ico`。

## v4.4.40

- **修复独立 WebUI 登录页不出现（浏览器缓存旧前端）**：
  - 现象：接口已正确返回 401「未授权：请填写访问口令」，但前端未跳转/未显示口令登录页。
  - 根因：独立服务静态资源此前加了 `Cache-Control: max-age=31536000`（一年强缓存），`index.html` 未加任何缓存头。升级到新版本后，浏览器可能命中缓存的**旧 index.html**，仍加载**旧版 JS**（如 v4.4.38 弹窗版/更早，无整页登录页），导致看不到口令页。
  - 修复：`standalone_webui.py` 的 `_handle_index` 为 `index.html` 显式添加 `Cache-Control: no-cache`，确保每次获取最新 index.html 及其引用的 hash 资源。
  - 用户操作：升级到 v4.4.40 后，如仍看到旧界面，请在浏览器**强制刷新（Ctrl+F5）或清缓存**。

## v4.4.39

- **独立 WebUI 认证改为「整页登录页」**（替代 v4.4.38 的弹窗方案）：
  - 需求：口令未输入或失效时，整个页面只显示登录页，**完全不渲染控制台内容**；口令正确后才进入控制台。
  - `App.vue`：新增认证状态机 `checking / unauthed / authed`。独立模式下启动先 `ping` 探测：
    - `unauthed`（需口令/口令失效）→ **只渲染登录页**（输入口令 → 确认进入），不显示侧边栏/任何控制台内容；
    - `authed`（已带正确口令）→ 渲染完整控制台；
    - `checking`（探测中）→ 显示简单加载占位，避免闪烁。
  - 登录页：居中卡片式设计（logo + 标题 + 口令输入 + 确认按钮），支持深色模式；口令错误/验证失败时停留登录页并给出错误提示。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2851 模块，0 错误）。

## v4.4.38

- **独立 WebUI 增加访问口令登录弹窗**：
  - 现象：独立服务配置了 token 时，页面加载后没有输入口令的地方，仅后台报 401，用户无法进入。
  - 修复（前端）：
    - `bridge.ts`：新增 `standaloneAuthState`（可订阅认证状态）、`setStandaloneToken`（存 localStorage）；`standaloneRequest` 收到 401 时触发 `authRequired` 状态。
    - `App.vue`：独立模式下启动时探测 `/api/ping`；若后端要求 token 则弹出「访问口令」登录框（密码输入 + 确认进入），校验通过后存 token 并重载页面进入；口令错误则继续停留弹窗。
    - 后端 `_handle_api` 对 `/api/ping` 同样做鉴权（未带 token 返回 401），作为前端探测的依据。
  - 体验：设置了 token 的独立服务，打开页面先看到口令输入框，输对才能进。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2851 模块，0 错误）。

## v4.4.37

- **修复独立 WebUI 静态资源 500（JS 加载失败）**：
  - 现象：独立服务能启动、`index.html` 能打开，但 `/assets/index-*.js` 返回 `500 Internal Server Error`（浏览器 `ERR_ABORTED`）。
  - 修复：`standalone_webui.py` 的静态文件处理不再用 aiohttp 的 `web.FileResponse`（在部分环境（Windows/容器）下会 500），改为**手动读取文件字节返回**，并显式设置 `content_type`（缺失时回退 `application/octet-stream`）与长缓存头；读取异常时返回明确的 500 JSON 而非静默失败。
  - 构建产物不变（`pages/anima-console-vue/` 结构正常），仅后端静态服务逻辑调整。
  - 附带：`favicon.ico` 缺失时返回 204 空响应，消除浏览器控制台 favicon 404 噪音（不影响功能）。

## v4.4.36

- **修复打包遗漏：独立 WebUI / 操作日志模块未打进 zip**：
  - **严重 bug**：`build_zip.ps1` 的 `$includeList` 漏掉了 `standalone_webui.py` 与 `oplog_store.py`，导致 v4.4.33~v4.4.35 打包出的 zip 里**没有这两个文件**。
  - 后果：用户升级后，`main.py` import 这两个模块失败被吞 → `self.standalone_webui=None`（独立 WebUI 打不开）、`self.oplog=None`（操作日志页空）。这解释了此前「独立服务没启动」「日志页空」等所有"改了没生效"现象，根因都是 zip 缺文件而非代码逻辑。
  - 修复：`build_zip.ps1` 文件清单补入 `oplog_store.py` 与 `standalone_webui.py`，并核对全部核心模块均已包含。
  - 强烈建议：升级到 v4.4.36 后，若此前装的是 v4.4.33~35，请**重新安装 v4.4.36 的 zip**，并确认插件目录出现 `standalone_webui.py`、`oplog_store.py`。

## v4.4.35

- **独立 WebUI 服务默认仅本机监听，支持配置监听地址**：
  - 安全修复：此前独立服务监听 `0.0.0.0`（所有网卡），未设 token 时局域网任何设备均可访问操作。现默认改为 `127.0.0.1`（仅本机，最安全）。
  - 新增配置项 `webui_standalone.host`：默认 `127.0.0.1`（仅本机）；如需局域网其他设备访问，改为 `0.0.0.0`，配置提示中强调「绑定 0.0.0.0 且不设 token 时局域网任何设备都可操作，务必设置访问口令」。
  - 启动日志在监听 `0.0.0.0` 时提示「未设 token 局域网任何设备均可访问」。

## v4.4.34

- **独立 WebUI 服务补齐 LoRA / 翻译调试接口**：
  - 独立版新增 `POST /lora/fetch`（C 站抓取封面+触发词+描述+底模）、`GET /lora/image`（LoRA 封面缩略图）、`POST /lora/upload_image`（封面上传）、`POST /translate/test`（翻译调试）。
  - 实现方式：复用 `WebUIApi` 的原始实现（`standalone_webui.py` 实例化 `webui_api.WebUIApi`），通过 aiohttp 请求适配器（`_AioReqAdapter`，适配 `request.query/json/body/headers`）+ 串行锁临时替换 `webui_api` 模块级 `request`/`json_response`/`error_response`，调用后还原，避免与 AstrBot 内嵌页并发冲突。
  - 至此独立服务已覆盖全部 WebUI 功能，可作为完整独立入口使用。

## v4.4.33

- **新增独立 WebUI 服务（standalone），与 AstrBot 内嵌页共存，绕开内嵌页的接口 404/超时问题**：
  - 背景：AstrBot 内嵌页依赖 `context.register_web_api` 挂载路由，常因插件未重载/路由未注册出现「接口 404 / 6s 超时」。
  - 新增 `standalone_webui.py`：用 aiohttp 启动一个**独立端口**的 HTTP 服务，直接提供静态前端（`pages/anima-console-vue/`）+ 全部后端 API（复用存储层 gallery/quota/oplog/token_store），浏览器访问 `http://服务器IP:端口` 即可，不依赖 AstrBot 路由。
  - `main.py`：`__init__` 初始化 `standalone_webui`；`initialize` 按配置启动、`terminate` 优雅停止（AppRunner 非阻塞，与 AstrBot 事件循环共存）。
  - 配置（`_conf_schema.json` 新增 `webui_standalone` 块）：`enabled`（是否启动）、`port`（端口，默认 8848）、`token`（访问口令，留空不鉴权）。修改后需重启插件生效。
  - 鉴权：设置 token 后，页面首次访问需输入口令（前端存 localStorage），所有 `/api/*` 请求需带 `Authorization: Bearer <token>` 或 `?token=`。
  - API 覆盖：config/schema、logs、records、oplog、gallery（stats/search/thumb/image/star/delete/restore/purge/tags/trash/backup）、quota（users/reset/config）、token（summary/reset）、stats（ranking/trend）。
  - 前端 `bridge.ts`：新增独立模式检测——无 AstrBot 桥接时（从独立端口打开），`apiGet/apiPost` 自动走同源 `HTTP /api/<endpoint>`（支持超时 AbortController），内嵌页仍走原 AstrBot 桥接，两者共存。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2851 模块，0 错误）。
  - 使用：先在插件配置开启 `webui_standalone.enabled` 并设端口（建议同时设 token），重启插件后浏览器访问 `http://127.0.0.1:端口`（内网用服务器实际 IP）。

## v4.4.32

- **oplog 诊断加固**：初始化成功后写入 `oplog_init` 自检事件，用于确认独立操作日志链路是否真正打通。若操作日志页仍为空，请检查：AstrBot 加载的插件目录是否完整包含 `oplog_store.py`（v4.4.31 新增文件），以及 AstrBot 启动日志是否出现 `[init] 操作日志已就绪`（出现且操作日志页有 `oplog_init` 记录 = 链路通）或 `[init] 操作日志初始化失败`（初始化异常，多为插件副本缺少 `oplog_store.py`）。

## v4.4.31

- **新增独立业务操作日志系统（oplog），与 AstrBot logging 完全解耦，保证关键事件不遗漏**：
  - 背景：此前日志页为空、且难以溯源「限额计数 2 但图库/出图记录仅 1」这类对账问题——依赖 AstrBot 的 logger 传播链不可靠，且业务事件没有结构化记录。
  - 新增 `oplog_store.py`：独立 SQLite（`data_dir/oplog.db`），结构化记录 `ts / event / user / session / summary / detail / ref_sha / extra`，事件类型包括：`draw_success`（生图成功）、`draw_fail`（生图失败）、`gallery_dedup`（图库去重命中）、`gallery_new`（图库新增）、`quota_inc`（限额扣减）、`quota_reset`（限额重置）、`config_save`（配置保存）、`gallery_delete/restore/purge/star/tags`（图库操作）。全程 try/except，日志失败绝不影响主流程。
  - `main.py`：
    - `__init__` 初始化 `self.oplog = OpLogStore(data_dir)`；
    - 出图成功 yield 后写 `draw_success`（带 user / seed / sha256 前 16 位 / 尺寸 / 耗时 / 工作流）；
    - 限额扣减 `_record_draw_used` 写 `quota_inc`（记录 total/hour/day，标注「每次成功出图 +1，与图库去重无关」）；
    - 新增 `_oplog_dedup` 回调，`archive_image` 去重命中时写 `gallery_dedup`（use_count 变化，解释「图库不新增行但限额照加」）。
  - `image_store.py`：`archive_image` 新增 `on_dedup` 回调参数，去重命中（含仅计数+1 的两处分支）时通知调用方写 oplog。
  - `webui_api.py`：新增 `GET /oplog` 接口（分页 + 事件/关键词/用户筛选）；配置保存、限额重置、图库收藏/删除/恢复/彻底删除/打标签等系统操作均写 oplog。
  - 前端日志页：新增「操作日志」tab，结构化表格展示（时间/类型/用户/摘要/详情），支持按事件类型筛选、搜索、分页。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2851 模块，0 错误）。

## v4.4.30

- **修复 WebUI 日志页长期为空**：
  - 背景：`/logs` 接口（读内存 `LOG_BUFFER` + 落盘 `data_dir/webui.log`）在出图后仍返回空，怀疑插件业务日志未进入 `logging.root` 的 handler 链。
  - 加固：`_install_webui_log_handler` 不再只把 handler 挂到 `logging.root`，而是**同时挂到 root 与本插件使用的 AstrBot logger**（`from astrbot.api import logger`），并强制 `propagate=True`，避免 AstrBot 自定义 logger 的传播链被关闭时业务日志丢失。内存环形缓冲 + `webui.log` 落盘两个 handler 一并双挂。
  - 若升级后日志页仍空，请确认：AstrBot 实际加载的插件副本是否为最新（非工作区代码未同步）；并检查插件数据目录下 `webui.log` 是否生成。

## v4.4.29

- **新增业务操作日志（解释「限额计数 > 图库/出图记录条数」对账问题）**：
  - 背景：用户反馈「当前小时只出 1 张图，但限额统计显示 2、图库/出图记录只能找到 1 张」。根因是图库 `archive_image` 按内容寻址（sha256）去重——产出与已有图完全相同的图片时只 `use_count+1`、不插入新记录，而限额 `record_used` 每次成功出图都 +1，两者口径天然不一致。
  - 新增日志（`data_dir/webui.log` 落盘 + WebUI 日志页可读）：
    - `image_store.archive_image` 去重命中时打印 `sha256 前 16 位` 与原/新 `use_count`，明确「本次不插入新行」；
    - `main.py` 出图成功 yield 后打印 `user / seed / sha256 前 16 位`，便于与图库去重日志对照；
    - `_record_draw_used` 扣减后打印 `total / hour / day` 三项计数（标注「每次成功出图 +1，与图库是否去重无关」）。
  - `quota_store.QuotaStore` 新增 `peek(user_id)` 只读方法，供日志读取当前计数（不改计数）。
  - 注：前端日志页此前"空"因无业务日志，现已补全；后端 `_install_webui_log_handler` 在 `initialize` 已挂载 root logger，业务日志会自动进日志页。本次无前端改动，日志页逻辑不变（`apiGet("logs")` 读 `webui.log`）。

## v4.4.28

- **前端 WebUI：放宽 `lora/fetch`（C 站抓取）前端超时从 6s 到 60s**：
  - 根因：`bridge.ts` 的 `apiPost` 默认超时仅 6s（`withTimeout` 兜底文案即此前报出的「`POST lora/fetch` 超时（6s 无响应，可能后端路由未注册或插件未重载）」），而后端 `lora_fetch` 最坏耗时约 10s（C 站 API）+ 6×15s（逐张下载候选封面），C 站稍慢即被前端 6s 先断开。
  - 修复：`apiPost` 新增第三个可选参数 `{ timeout }` 透传给 `bridgeRequest`；`LorasView.vue` 与 `WorkflowsView.vue` 的 `lora/fetch` 调用均传入 `{ timeout: 60000 }`，对应 `message.loading` 时长同步放宽到 60s。其他接口维持默认 6s 不变。
  - 注：此改动仅解决「路由存在但 C 站慢 → 前端先超时」一类问题；若仍报「未找到该路由」（404），属后端路由未注册，需确认 AstrBot 实际加载的插件副本是否为最新（非工作区代码未同步）。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2851 模块，0 错误）。

## v4.4.27

- **前端 WebUI 弹窗修复（LoRA 编辑/删除）**：
  1. **编辑/删除确认弹窗点击后不关闭**：根因为 `apiPost` 失败路径未兜底关闭——`saveEdit` 的 `editShow.value=false` 写在 `try` 内 `apiPost` 之后，保存接口一抛错（走 `catch`）就不关；`removeLora` 的 `onPositiveClick` 为 async，`apiPost` 一旦 reject，Naive `useDialog` 在回调 rejected 时不自动关闭弹窗（但 `splice` 已同步执行，故表现为「已经删了但弹窗还在」）。修复：`saveEdit` 将 `editShow.value=false` 移入 `finally`，无论成功失败都关闭（失败已有错误提示）；`removeLora` 改为乐观更新（确认即同步移除前端项并立即 resolve 关闭弹窗，保存改为后台 `.then/.catch`，失败则重新 `load()` 还原列表）。
  2. **编辑弹窗占满屏幕**：`n-modal` 经 teleport 渲染到 `<body>`，其 `class="lora-modal"`/`class="wf-modal"` 宽度样式定义在**组件 scoped `<style>`** 内，scoped 属性选择器无法命中 teleport 元素，导致 `width:680px; max-width:92vw` 完全失效、弹窗占满全屏。修复：将 `.lora-modal`/`.wf-modal` 宽度定义从 LorasView/WorkflowsView 的 scoped 样式迁移到 `App.vue` 的**全局非 scoped `<style>`**，桌面固定宽度、移动端限宽 `92vw`。（`CoverPicker` 本就用内联 `min(680px,92vw)`，不受影响。）
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2851 模块，0 错误）。

## v4.4.26

- **前端 WebUI 移动端适配（第二轮修复）**，针对实测发现的四个问题：
  1. **下拉/选择项文本过长不换行**：在全局样式（App.vue 非 scoped `<style>`）中给 Naive `n-base-select-option__content` 与已选文本 `n-base-selection__input` 加 `white-space:normal; word-break:break-word; overflow-wrap:anywhere`，长选项在移动端自动换行不再溢出/截断。
  2. **分页器移动端放不下**：`Pager.vue` 新增 `@media (max-width:768px)`——隐藏「每页数量选择器」与「跳页」控件，仅保留页码（n-pagination 自身会折叠为省略号），整体居中并允许横向滚动兜底；`.pager` 加 `justify-content:center; width:100%`。
  3. **图库页面看不到图片**：根因为上一版把 `.app-content` 改为 `overflow:auto` 破坏了 `height:100%` 高度链，导致图库/表格的 `flex:1` 内部滚动区塌缩。修复为移动端 `.app-content` 仍 `overflow:hidden` 由各视图内部自管滚动；同时给 `.gal-item` 加 `min-height:200px` 兜底、`.gal-grid` 加 `align-items:start` 防止 grid `stretch` 拉伸破坏 `aspect-ratio`、`.gal-scroll` 加 `min-height:320px` 兜底，保证封面在短屏也可见。
  4. **表格高度太低（短屏手机看不到内容）**：图库/限额/日志三处表格容器原本仅靠 `flex:1 + min-height:0`，在移动端被上方标题/工具栏堆叠挤占而压扁。现给 `.gal-scroll`/`.table-wrap`/`.table-scroll` 在移动端分别加 `min-height:320/280/300px` 兜底，保证至少可见数行且内部滚动。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2851 模块，0 错误）。

## v4.4.25

- **前端 WebUI 移动端适配（响应式）**：未改组件结构，纯 CSS 媒体查询（断点 `max-width: 768px`），不依赖 AstrBot 外层 iframe 是否带 viewport（已确认 `index.html` 含 `<meta name="viewport">`）。
  - 整体布局：≤768px 时 `.app-shell` 由横向改为纵向，左侧 200px 侧边栏改为**顶部横向导航条**（菜单可横向滚动、隐藏品牌副标题、隐藏折叠按钮），主区全宽并改用 `100dvh` 规避移动端地址栏高度抖动。
  - 各视图 `view-head`（标题 + 按钮）改为竖向堆叠、按钮换行；工具栏固定宽度控件（搜索框 280/220/200/320px、分页 140px、类型选择 110/120px 等）在窄屏改为全宽换行，避免溢出。
  - 表单类：ConfigField 的 int/number 框（140px）与滑块并排改为纵向堆叠；ConfigSection / WorkflowsView / LorasView 的 `form-grid` 由两列退化为单列。
  - 图库：网格在窄屏退化为单列（并兜底 `minmax(140px,1fr)`）；**移动端无 hover，收藏/删除/重载图标改为常显**，否则手机无法操作。
  - 弹窗：LorasView（520/680px）、WorkflowsView（720px）的内联固定宽度改为 class + `max-width:92vw`，移动端限宽 92vw 防溢出；ImageViewer 详情弹窗图片 `max-width:92vw`、图生图并排改纵向堆叠、信息面板转底部。
  - 构建产物 `pages/anima-console-vue/` 已重新生成并通过 `vite build`（2851 模块，0 错误）。

## v4.4.24

- **图库封面右上角新增收藏 / 删除图标**：
  - 收藏（★）：点击直接切换收藏/取消收藏，复用 `gallery/star`；已收藏时星标高亮且常显（便于辨认）。
  - 删除（🗑）：点击弹出 `n-popconfirm` 二次确认「确定删除这张图片吗？将移入回收站。」，确认后移入回收站（沿用 `gallery/delete`，不重复弹整页 `dialog`）。
  - 两个图标 hover 整卡时浮现；点击均 `@click.stop` 避免误触发大图查看。删除逻辑从 `onDelete` 拆出核心 `deleteImage`，查看器内的整页确认弹窗仍走 `onDelete`。

## v4.4.23

- **修复插件页在 sandbox iframe 下因 localStorage 抛 SecurityError 而整页崩溃**（这才是「接口已返回数据但封面不渲染」的真相，而非之前的响应式推测）：AstrBot 插件页运行在缺少 `allow-same-origin` 的 sandbox iframe 中，直接访问 `localStorage` 会抛 `SecurityError`，导致 JS bundle 在初始化阶段中断、后续所有逻辑（含缩略图渲染）都不执行。
  - 新增 `webui-src/src/api/storage.ts`：`lsGet/lsSet` 安全封装，首次访问探测可用性，失败时降级到内存 Map，**绝不向上抛错**。
  - 三个视图（GalleryView / LogsView / TokenView）中所有裸 `localStorage` 调用统一替换为 `lsGet/lsSet`，覆盖每页数量缓存、NSFW 模糊开关等。
  - 注：sandbox 下 localStorage 不可用时会降级为内存存储，刷新页面后“每页数量”等偏好不再持久（仅本次会话有效），但页面不再崩溃。

## v4.4.22

- **修复图库封面「接口已返回 base64 但不渲染」**：根因是 `thumbCache` 用动态 key（sha）赋值，在 `v-for` + 异步预取的场景下 Vue 不一定对该新增 key 建立响应式依赖，导致 data URL 写进了缓存但 `<img :src>` 不重渲染。
  - 进入列表即**预填充 `thumbCache` 的所有 key 为 undefined**，确保首屏就建立响应式依赖，后续赋值必然触发重渲染。
  - 缩略图请求超时从 6s 放宽到 15s（大原图 Pillow 压图可能更久，避免被 `withTimeout` 吞掉）。
  - 封面 `<img>` 增加 `@error` 兜底：data URL 解码失败（损坏/超大）时标记 `thumbFailed` 并显示「重载封面」按钮，可单独重试。

## v4.4.21

- **修复图库部分封面“一直不加载” + 新增单图重载封面**：
  - 根因：列表首屏对每页所有图（默认 20 张）一次性并发请求缩略图，一次性压垮后端导致部分请求超时失败；且失败被 `.catch(() => {})` 静默吞掉，失败的图永久停留在占位符、无重试入口。
  - 改为**限并发预取**（默认最多 4 个在途请求），显著降低批量超时；失败的 sha 记入 `thumbFailed`，不再被永久丢弃。
  - 网格每一项在封面未加载/加载失败时，**hover 显示「↻ 重载封面」按钮**，点击单独重新拉取该图缩略图（后端仍生成失败会提示“原图可能已损坏”），可针对个别图反复重试。

## v4.4.20

- **新增人工标记/取消 NSFW（误判纠正）**：自动 NSFW 检测存在误判，现支持在大图查看器中手动纠正。
  - 后端 `image_store.set_nsfw(sha256, on)` 直接写入 `nsfw` 字段并置 `nsfw_checked=1`（人工已确认，不会被一键扫描覆盖回去）。
  - 新增接口 `POST /gallery/set_nsfw {sha, on(0/1)}`。
  - 前端大图查看器（ImageViewer）在 NSFW 行新增「标记为 NSFW」/「取消 NSFW」按钮：未标记/未检测图显示「标记为 NSFW」，已标记图显示「取消 NSFW」；操作成功后会同步更新画廊网格的 NSFW 状态，无需刷新。

## v4.4.19

- **分页每页数量缓存到 localStorage，刷新页面后保持不变**：图库（GalleryView）、出图记录（LogsView）、配额明细（TokenView）三个页面的每页数量，切换后写入 `localStorage`（key 分别 `anima_gallery_page_size` / `anima_logs_page_size` / `anima_token_page_size`），页面刷新或重开仍保留上次选择，不再每次重置为默认值。

## v4.4.18

- **GIF 图生图只取第一帧，避免连发多张图**：此前传入 GIF 做图生图时，整张动图原样上传给 ComfyUI，其 LoadImage 节点会把多帧展开导致「连续发送很多张图片」。现图生图注入前统一检测 GIF，用 Pillow 提取首帧转存为静态 webp（落 temp/ 目录，随 24h 清理），再上传/注入/归档，确保只取第一帧。非 GIF、或无 Pillow 环境会降级为原样上传。

## v4.4.17

- **大图「取消模糊/设为模糊」改为纯前端临时切换**：此前该按钮会调用 `gallery/set_blur` 写数据库。现改为只在前端临时切换该大图的模糊/清晰，便于查看，**不请求接口、不改数据库**；关闭大图重新打开后按 `nsfw`/`nsfw_blur` 恢复默认。按钮文案与高亮状态改为反映当前临时模糊状态。

## v4.4.16

- **大图单图检测后，图库列表封面实时同步模糊（无需刷新/重新搜索）**：此前在大图里点「检测」只更新大图局部对象，图库列表封面需刷新页面或重新搜索才会模糊。现大图检测成功后派发 `anima:nsfw-updated` 事件，图库列表监听并按 sha 在本地同步该图的 `nsfw`/`nsfw_score`/`nsfw_checked`，封面即时模糊，**不重新请求接口**；组件卸载时自动清理监听。

## v4.4.15

- **出图记录（日志页）缩略图支持 NSFW 模糊**：出图记录表格的预览缩略图，对 NSFW 图同样按 `nsfw` + 全局模糊开关 + 单图 `nsfw_blur` 做模糊处理（并在右上角加 🔞 角标），与图库封面行为一致。逻辑复用图库相同的全局开关（localStorage `anima_gal_nsfw_blur`）。

## v4.4.14

- **修复打包漏掉 `nsfw_detector.py` 导致 NSFW 检测不可用**：此前 `build_zip.ps1` 的打包清单（`$includeList`）没有包含新模块 `nsfw_detector.py`，导致打出的所有 zip 都缺该文件，用户安装后 `import nsfw_detector` 失败，检测器加载报「无法加载检测器」——即使依赖已装好也无用。现已在打包清单中补上 `nsfw_detector.py`。

## v4.4.13

- **NSFW 依赖安装提示改回 Naive UI dialog 并提升层级**：上一版改用 `window.alert`，但 WebUI 运行在 iframe 沙箱中（未开 `allow-modals`），`alert()` 被浏览器直接忽略、无法弹出。现改回 Naive UI `dialog.warning`，并在 App.vue 全局把 dialog 容器的 z-index 提升到 10001（高于大图查看器的 9999），确保弹窗既正常显示、又不被大图查看器遮挡。

## v4.4.12

- **NSFW 检测不可用时返回真实错误原因**：此前检测器不可用一律返回硬编码「请先安装 onnxruntime + opennsfw-onnx」，掩盖了真实原因（可能是依赖缺失，也可能是模型初始化失败/模型文件异常）。现检测器记录 `last_error`，`gallery/check_nsfw`、`gallery/scan_nsfw` 返回「NSFW 检测不可用：<真实原因>」，便于定位问题（如模型加载失败的具体异常）。

## v4.4.11

- **NSFW 检测器装好依赖后无需重启即可生效**：原实现把「依赖缺失」标记为永久失败（`_init_failed`），且依赖可用性在模块加载时缓存，导致用户后装 `onnxruntime`/`opennsfw-onnx` 后仍提示不可用、必须重启进程。现改为每次调用动态检查依赖、失败不再锁死（仅 10 秒防刷日志），装好依赖后重新点「检测」即可直接生效（无需重启）。

## v4.4.10

- **修复大图内点检测时 NSFW 安装提示被大图遮挡**：NSFW 检测不可用的弹窗原用 Naive UI dialog，其层级低于大图查看器的全屏覆盖层（z-index: 9999），会被遮住。改为原生 `window.alert`，必定显示在浏览器最顶层，不再被遮挡。

## v4.4.9

- **NSFW 依赖安装提示改为引导 AstrBot 内置安装入口**：把弹窗文案从「执行 pip 命令」改为「在 AstrBot 日志页右上角的『安装 pip 库』入口依次填入 `onnxruntime`、`opennsfw-onnx` 并安装」，更贴合实际使用方式。

## v4.4.8

- **NSFW 检测不可用时前端弹窗提示安装命令**：单图「检测/重新检测」与「一键检测」在 NSFW 检测器不可用（未安装 `onnxruntime` + `opennsfw-onnx`）时，会弹出明确提示框，给出安装命令 `pip install onnxruntime opennsfw-onnx`，替代原来仅有的一行错误 toast。
- 注：单图检测首次点击可能同时发出多个「不同路由风格」的探测请求（`/gallery/check_nsfw`、`/astrbot_plugin_comfyui_anima/gallery/check_nsfw` 等），这是前端 bridge 为兼容不同 AstrBot 版本的路由自动探测机制，属一次性开销，成功后会自动缓存路由风格，后续请求只发一个。

## v4.4.7

- **修复 `gallery/check_nsfw` 400（单图检测）**：`check_nsfw` 查询用精确匹配 `sha256=?`，前端传的 sha 可能是内容寻址前缀（sha256[:16]），导致查不到而返回 400「未找到该图」。现改为前缀 `LIKE` 匹配并取第一条；`set_nsfw_blur` / `clear_nsfw_blur` 同步改为「先解析完整 sha 再更新」，避免前缀 UPDATE 命中多条。

## v4.4.6

- **修复 NSFW 检测报 `No module named 'nsfw_detector'`**：`image_store` 里对 `nsfw_detector` 用的是绝对导入 `from nsfw_detector import ...`，在 AstrBot 用相对导入加载插件时找不到模块，导致归档 NSFW 检测异常（但不阻塞归档）。现改为模块级兼容性导入 `_get_detector()`（先试相对导入 `.nsfw_detector`，再退回到绝对导入 `nsfw_detector`），所有调用点统一走它；检测不可用时静默降级。

## v4.4.5

- **修复图库封面出图人昵称与类型标签重叠**：`.gal-user` 昵称标签原先放在顶部 overlay 容器内，`bottom` 定位相对该容器导致与左上角「文生图/图生图」类型标签重叠。现将其移出 overlay、作为封面项直接子元素，定位到图片左下角（`z-index` 提升），不再重叠。
- **出图人昵称最多显示 8 个字**：封面昵称超过 8 个字自动省略号截断，完整昵称悬浮显示（title）。

## v4.4.4

- **配置栏分区调整**：将原本合并在一起的「服务器与模型」折叠组拆分为三个**同级独立**折叠组——「服务器与模型」（`comfyui_servers`）、「工作流列表」（`workflows`）、「LoRA 列表」（`loras`），默认展开服务器与工作流两组，更清晰便于单独配置。

## v4.4.3

- **图库「一键检测」后台扫描 + 进度查看**：
  - WebUI 图库工具栏新增「一键检测」按钮，后台线程扫描所有未检测的图（不阻塞界面）。
  - 新增「↻」刷新进度图标按钮，手动点击即可查看检测进度（**不用轮询**）；检测中显示「检测中 已扫/总数」，完成后显示上次检测结果并自动刷新列表。
  - 后端 `gallery/scan_nsfw` 改为后台启动，新增 `gallery/scan_nsfw_progress` 查进度；`image_store` 新增 `scan_nsfw_start()` / `scan_nsfw_progress()` / `scan_nsfw_progress`，后台线程用独立 SQLite 连接避免跨线程共用连接。

## v4.4.2

- **图库封面显示出图人昵称**：封面左下角新增昵称角标（`user_name`），一目了然知道图是谁出的；昵称过长自动省略。
- **大图详情 SHA 完整展示**：SHA 不再截断，改为完整展示全部字符（可点击复制），方便对照/检索。

## v4.4.1

- **大图查看器支持单张 NSFW 检测**：WebUI 图库大图详情的信息面板新增「检测 / 重新检测」按钮（未检测过显示「检测」，已检测显示「重新检测」），点击即对该张图做一次 open_nsfw 检测并写回 `nsfw` / `nsfw_score` / `nsfw_checked`，随后立即刷新显示判定与置信度。未检测的旧图也能单独测出分数。
- **新增后端接口** `gallery/check_nsfw`（GET ?sha=xxx）用于单图检测；`image_store` 新增 `check_nsfw(sha)` 方法。

## v4.4.0

- **图库新增 NSFW 检测**（基于本地 open_nsfw 模型，离线、保护隐私）：
  - 新增 `nsfw_detector.py`：懒加载封装 `opennsfw-onnx`（模型内置在包内约 22.5MB），容错降级——依赖/模型缺失时检测不可用但不阻塞归档。
  - `images` 表新增 `nsfw` / `nsfw_score` / `nsfw_blur` / `nsfw_checked` 字段（旧库自动 ALTER 兼容）。
  - 归档时自动检测打标；`image_store.scan_nsfw()` 支持手动扫描旧图（默认只扫未检测的，可全量重扫）。
  - 检索支持 `nsfw` 筛选（`0`=仅常规 / `1`=仅 NSFW / 空=全部），统计接口返回 NSFW 数量与未检测数。
- **WebUI 图库 NSFW 展示控制**：
  - 工具栏新增 **NSFW 筛选**下拉（全部 / 仅常规 / 仅 NSFW）与 **NSFW 模糊**全局开关（localStorage 持久化，一键开/关所有 NSFW 图模糊）。
  - NSFW 缩略图默认模糊遮罩（🔞 点击查看）；大图查看器同样默认模糊，可「点击查看」临时看清。
  - **单图开关**：大图信息面板提供「取消模糊 / 设为模糊」按钮，写回该图 `nsfw_blur` 字段；信息面板显示 NSFW 判定与置信度。
- **新增 API**：`gallery/set_blur`（单图模糊设置）、`gallery/scan_nsfw`（手动扫描）；`gallery/search` 支持 `nsfw` 参数。
- **依赖**：`requirements.txt` 新增 `onnxruntime>=1.15.0`、`opennsfw-onnx>=0.1.0`（未安装时 NSFW 检测不可用，不影响其余功能）。
- **配置**：`gallery` 新增 `nsfw` 子配置（`enabled` 启用开关 / `threshold` 判定阈值默认 0.5 / `blur_default` 默认模糊）。
- 注意：本版暂**不**对检索/发图做强制 NSFW 过滤，仅标记 + 模糊展示，过滤策略后续版本再定。

## v4.3.8

- **修复 Token 统计接口报 `name 'conn' is not defined`**：v4.3.7 为支持「今天/昨天」自然日区间改造 `token_store` 时，`list_detail` 误删了 `conn = self._conn_get()` 定义但仍用 `conn.execute`，导致打开 Token 用量页报错。已改为直接 `self._conn_get().execute`。经临时脚本验证，`query_summary` / `list_scenes` / `list_users` / `list_models` / `list_detail` / `count_detail` / `list_daily` / `list_hourly` 在昨天区间下均正常。

## v4.3.7

- **WebUI 统计页加「昨天」选项**：生图统计（`StatsView`）与 Token 用量（`TokenView`）的时间范围都新增「昨天」，可查看昨天的生图排行 / token 用量（后端 `stats/ranking`、`token/summary` 支持 `yesterday` 参数，按自然日「昨天 0 点到今天 0 点」精确统计）。
- **修复 Token 用量「今天」在凌晨混入昨天数据**：此前「今天」的汇总卡片用的是「滚动 24 小时」（`query_summary(days=1)`），凌晨 1 点前点「今天」会把昨天一整天的数据也算进来。现「今天」改为**自然日今天 0 点起**统计（不含昨天），汇总 / 场景 / 用户 / 模型 / 明细 / 趋势全部用自然日边界，与趋势图一致。
- **每日 Token 消耗趋势空态加提示**：趋势为空（无记录）时显示「该时段无 token 消耗记录，请切换范围或等待使用后刷新」，替代原来的「暂无数据」。
- **`/绘图排行` 指令加日期参数**：支持 `/绘图排行 [今天|昨天|周|月|全部]`（默认今天），与 `/绘图统计` 的日期参数一致。`/绘图帮助` 与 README 指令表已同步。

## v4.3.6

- **修复「说发两张但只发一张、第二张怎么都出不来」**：`draw_auto` 的会话级预算 `_llm_draw_budget` 记账有误——它按「剩余配额 allowed」记入时间戳，而不是按「实际出图张数」。导致用户要两张时，第一次只出 1 张却把 3 个预算名额全占满，90 秒窗口内后续调用全被误判「预算用尽」而拦截，第二张永远出不来。现改为只按实际出的张数记账，1 张只占 1 个名额，多张能正常逐张发出，画满上限才停。
- **强化预算拦截提示**：预算用尽时，返回文本明确告知模型「画图已完成、必须简短收尾、【绝对不要】再次调用画图工具或用相同参数重试；只有用户下一条新消息明确要求再画才继续」，避免模型因「任务没完成」反复调用导致重复刷屏。
- **新增同参去重（防模型死循环）**：`comfyui_draw` / `comfyui_img2img` 在 30 秒窗口内用「相同 prompt + 相同 seed」重复调用时，判定为模型无脑重试/死循环，直接拒绝。模型画多张本应改变 seed，相同参数即为重复生成同一张图。伴侣插件主动调用（带 source）不受此限制。

## v4.3.5

- **修正「用户没提数量也出 3 张」的问题**：v4.3.4 引入了 `default_count` 并把「模型没传 count」一律按默认 3 张处理，导致用户只说了「画张图 / 画个女孩」（完全没提数量）也会一次出 3 张，误伤。现彻底修正，去掉 `default_count` 配置，改为由模型按用户意图区分：
  - 用户**完全没提数量**（如「画张图」）→ 固定出 **1 张**（还原 v4.3.3 行为）；
  - 用户说**具体数字**（如「来 3 张」「来 5 张」）→ 按数字出；
  - 用户说**泛化多张表达**（如「来几张 / 再来几张 / 发点图 / 一些 / 多画几张」，没给具体数字）→ 出 **3 张**。
  - `comfyui_draw` / `comfyui_img2img` 的工具描述与 `count` 参数说明已同步这三条规则；`count` 参数保留默认 0（未指定），代码未指定时固定出 1 张。`draw_auto` 配置恢复为 `max` / `window` / `admin_exempt` 三项。

## v4.3.4

- **（已废弃）`draw_auto` 拆出 `default_count` 配置**：曾试图区分「默认几张」与「单次上限」，但因把「用户没提数量」误判为默认多张、导致普通请求也一次出 3 张，已在 v4.3.5 移除并修正，此条目仅作记录。

## v4.3.3

- **修复「模型自己连续画图停不下来」**：AI 对话里模型有时会基于上下文中较早的负面反馈（如「画得不对」「再来一张」）自我驱动地反复调用画图工具，一张接一张。现新增会话级出图预算 `draw_auto`（配置项）：
  - `max`（默认 3）：一次用户请求里模型连续画图最多出这么多张，达到即强制停止并提示等待用户指示；
  - `window`（默认 90 秒）：此秒数内连续出图视为同一次请求的连发；
  - `admin_exempt`（默认 true）：管理员是否豁免此限制。
- **支持一次出多张**：`comfyui_draw` / `comfyui_img2img` 新增 `count`（张数）参数，用户说「来 3 张 / 发几张」时按张数出（"几张"未给具体数默认 3 张），逐张循环出图并统一发送。
- **强化出图后返回文本**：明确告知模型「本次已出图，不要自己再主动连续画图；只有用户当前消息明确要求改图/加图/再来几张时才再次调用；也不要基于历史里较早的负面反馈继续画」。

## v4.3.2

- **移除「伴侣插件提示词过滤」功能**：该功能已不再使用，现已彻底移除——删除配置项 `filter_companion_prompt`、专属格式化方法 `_format_companion_prompt` 及其在 `llm_draw` 里的过滤分支。提示词现原样透传给 ComfyUI 出图（通用拆分 `_split_external_prompt` 仍在 `llm_img2img` 中保留使用）。

## v4.3.1

- **`/绘图lora`（`/loralist`）输出简化**：只返回 LoRA 名称，去掉别名/分类/底模/文件等冗余信息；新增可选分类过滤 `角色` / `风格`，如 `/绘图lora 角色` 只列角色 LoRA。
- **新增 `/绘图工作流lora 工作流名`**：列出指定工作流可使用的 LoRA（按底模匹配），如 `/绘图工作流lora 动漫`，方便为某工作流快速选可用 LoRA。`/绘图帮助` 与 README 指令表已同步。

## v4.3.0

- **LoRA / 工作流大图详情修复黑底与关闭交互**：封面大图四周不再出现大片黑色背景（去除 `.iv-imgwrap` 的黑色块，图片浮于暗色遮罩上，视觉更接近图库大图）；点击左侧任意区域（含图片周边）即可关闭大图，右侧字段面板点击不关闭。版本号按规则进位到 4.3.0（小版本 Z 已超 10）。

## v4.2.31

- **LoRA 描述支持渲染 HTML**：此前 LoRA 详情中的描述若含 HTML 标签（如 C 站描述里的 `<strong>`、`<p>`、`<br>`）会以纯文本显示。现新增 `sanitizeHtml` 白名单净化工具，在详情弹窗与大图详情中按净化后的 HTML 渲染描述；仅保留安全标签与属性、剥离脚本/事件属性与危险协议，杜绝 XSS。

## v4.2.30

- **为英文指令补充中文别名**：`/img2img` → `/图生图`（/图转图）、`/loralist` → `/绘图lora`（/绘图LoRA / lora列表）、`/queuestatus` → `/绘图队列`（/队列状态）、`/workflows` → `/绘图工作流`（/工作流列表）。中文别名与英文指令等价，参数解析已同步适配（`_strip_command` 支持多触发词剥离）。`/绘图帮助` 与 README 指令表已改为展示中文指令（标注英文兼容写法）。

## v4.2.29

- **修复 `/loralist` 提示"工作流未配置 LoRA"**：此前 `/loralist` 默认列出的是**当前（默认）工作流**配置的 LoRA，当默认工作流未配置 LoRA 时就会提示「工作流「动漫」未配置任何 LoRA」，与用户「列出全部 LoRA」的直觉不符。现改为默认列出**全局 LoRA 库**（名称/别名/分类/底模/文件）；如需查看某工作流实际启用的 LoRA，加 `--wf 名称` 即可（保留原工作流视图）。

## v4.2.28

- **新增 `/绘图帮助` 指令**：只展示常用中文指令 + 一句话说明的简单帮助（画图/画/绘图/图生图/LoRA/工作流/统计/排行/状态/图库等），别名 `画图帮助`/`作图帮助`/`绘图说明`/`画图说明`；与 `/drawhelp`（完整参数帮助）互补。README 指令表已同步。

## v4.2.27

- **LoRA / 工作流大图详情封面自适应铺满**：封面大图不再保持原始小图尺寸，而是占满左侧展示区（宽度或屏幕高度，取较小约束自适应），`object-fit: contain` 保持比例居中，小图也会放大铺满，浏览体验更好。

## v4.2.26

- **LoRA 新增分类（角色 / 风格）**：LoRA 配置新增 `category` 字段（可选：角色 / 风格 / 未分类）。WebUI LoRA 库新增分类筛选栏（与底模筛选叠加），卡片、详情弹窗、编辑表单与大图详情均展示分类。
- **`comfyui_loras` 工具支持按分类过滤**：新增 `category` 参数（角色 / 风格），输出行附带分类标签；可按「用户要某角色 / 某风格」缩小查询范围。
- **强化 AI 对话的 LoRA 查找引导**：此前用户说「用某某风格 / 某某画风 / 画某某」时，大模型常直接跳过 LoRA 查找、留空 `loras`。现强化 `comfyui_loras` 与 `comfyui_draw`/`comfyui_img2img` 的工具描述：明确要求「用户提到风格 / 画风 / 角色时，即使没给具体 LoRA 名，也必须先调 `comfyui_loras` 查匹配 LoRA 再填入」，减少跳过查找的情况。

## v4.2.25

- **修复 LoRA 抓取未填充 C 站标题（别名）**：此前新版 WebUI 抓取 LoRA 时漏掉了「C 站标题并入别名」逻辑（旧版会把标题追加进别名 keywords）。现恢复：抓取时若 C 站返回标题且当前别名中不存在，则并入别名（支持换行/逗号分隔，避免重复）。触发词、描述、底模等其余字段填充逻辑保持不变。

## v4.2.24

- **修复 LoRA 抓取底模大小写/匹配问题**：此前抓取时直接把 C 站返回的 `baseModel` 原样存入（如 `Anima`），而编辑下拉与底模筛选只有小写选项（`anima` 等），导致无法正确匹配选中。现后端 `lora_fetch` 新增 `_normalize_base_model` 归一化（转小写 + 白名单过滤，不在白名单视为通用），前端 `fetchLora` 同步兜底归一化，并在加载时修正存量 LoRA 的大写/非法底模值。

## v4.2.23

- **README 图库指令表改为三列**：图库（`/gallery`、`/图库`）指令说明表格从两列（指令/说明）改为三列——指令、中文指令、说明，逐一列出每条子命令的英文与中文写法（列表/搜索/标签/找标签/取图/收藏/取消收藏/收藏列表/保存/统计）；同时去掉已关闭的删除子命令，补上收藏列表（`starred`）子命令。

## v4.2.22

- **README 指令文档补全**：补充此前新增但未写入文档的指令说明——`/绘图统计` 的时间范围参数（昨天/周/月/全部）、新增的 `/绘图排行`、`/拉黑`、`/解黑`、`/黑名单` 指令，以及 `/绘图状态` 展示生图限额配置；并补充图库指令的中文入口 `/图库`（含中文子命令说明）。

## v4.2.21

- **恢复「抓取时选择封面」功能**：此前新版 WebUI 抓取 LoRA / 工作流封面时只自动取第一张候选图，无法像旧版那样选择封面。现新增 `CoverPicker.vue` 封面选择弹窗——抓取返回**多张候选封面**时，弹出候选图网格，点击一张作为封面后再保存；仅一张时仍自动采用。

## v4.2.20

- **LoRA / 工作流「查看封面」改为「大图详情」模式**：点开卡片封面不再弹出居中单图的小预览窗，改为全屏大图详情——左侧大部分区域展示封面大图，右侧展示字段信息（LoRA：名称/别名/底模/模型/默认权重/触发词/预设/描述/C 站链接；工作流：名称/别名/底模/服务器/工作流文件/Anima 模式/默认尺寸/预设 LoRA/C 站链接）。由新组件 `ItemViewer.vue` 统一实现，废弃原 `ImagePreview.vue`。
- **移除「加载预览」等待提示**：此前每次点开封面都会弹出 `message.loading("加载预览…")` 且要等封面请求返回才消失。现改为打开大图详情后由组件内"封面加载中…"占位反馈，封面异步加载完成即显示，不再弹全局 loading 消息。

## v4.2.19

- **WebUI LoRA 库新增底模分类筛选**：LoRA 库卡片区上方新增「底模」筛选栏，可按底模分类（全部 / anima / z-image-turbo / krea2 / illustrious / 通用）一键过滤卡片，并实时显示各分类下的 LoRA 数量；当前分类无结果时给出空态提示。仅新版控制台生效（旧版控制台不再维护）。

## v4.2.18

- **WebUI 配置页字段名中文化**：配置项标题与子字段名不再直接显示英文 key，改为优先使用 schema 里的中文 `label`/`description`（如「ComfyUI 服务器列表」「服务器名称」「服务地址」等），无中文说明时才回退英文字段名。新旧控制台均生效；新版还支持在 schema 中为特定字段额外指定 `label` 作为更短的标题。

## v4.2.17

- **新增绘图黑名单**：可按「群」和「人」（QQ 号）拉黑，被拉黑后无法使用任何画图方式（指令绘图、AI 对话画图、伴侣插件等），在统一入口 `_do_draw` 拦截。新增 `blacklist` 配置块（`enabled` 开关、`users` 黑名单用户、`groups` 黑名单群、`admin_exempt` 管理员豁免）。
- **新增黑名单管理指令**（仅管理员）：`/拉黑 [群|用户] 号码`、`/解黑 [群|用户] 号码`、`/黑名单`（查看列表）。拉黑时自动开启开关；全部清空时自动关闭。
- **WebUI 配置页**：「权限与图库」分组新增「绘图黑名单」配置项（新旧控制台均已接入），管理员可直接在控制台编辑。

## v4.2.16

- **修复 WebUI 封面加载慢 / 加载几张就停住**：LoRA 库与工作流界面的封面图此前在加载时用 `forEach` **一次性并发**发起所有请求，而 AstrBot 的 postMessage 桥接是串行/有限并发处理，请求一次涌入会把桥接队列堵死，表现为"加载几张就卡住、必须刷新页面才能恢复"。现新增全局 `v-cover-lazy` 指令，封面改为**视口懒加载 + 受限并发（同一时刻最多 3 个）+ 全局缓存**：只加载可见封面、队列逐个处理不再打爆桥接、同名封面只请求一次。封面大图预览改为点击时按需请求。

## v4.2.15

- **`/绘图统计` 支持时间范围**：新增可选参数，`/绘图统计`（默认今天）、`/绘图统计 昨天`、`/绘图统计 周`（最近一周）、`/绘图统计 月`（最近 30 天）、`/绘图统计 全部`。出图数量、Token 用量、热门工作流 Top5 均跟随所选范围。新增 `image_store.range_stats(start_ts, end_ts)` 支持按任意时间区间精确统计成功成品图数量与热门工作流。
- **`/绘图状态` 展示生图限额配置**：末尾追加「生图限额配置」——开关状态、全局总次数/每小时/每天上限（-1 为不限）、管理员豁免，以及今日全群已生图次数。
- **新增 `/绘图排行` 指令**（别名 `drawrank`/`画图排行`）：展示今日生图数量前五名用户（🥇🥈🥉...），排除伴侣插件等非真人自动生图记录，展示 QQ 号对应的昵称（无昵称回退为 QQ 号）。

## v4.2.14

- **WebUI 大图查看器补充「触发消息」展示**：图片信息面板新增「触发消息」字段，展示触发本次生图的用户消息原文（`trigger_msg`），与旧版控制台一致；该字段来自图库元数据，无记录时自动隐藏。
- **Token 用量「明细」改为后端分页**：明细不再一次性返回全部（数据量大时会拉取过重、渲染卡顿）。`token/summary` 新增 `page`/`page_size` 参数，后端 `list_detail` 支持 `offset`/`limit` 并新增 `count_detail` 统计总条数；WebUI 明细表下方接入分页器，支持每页条数切换（10~100），切换时间范围/合并插件时自动回到第 1 页。

## v4.2.13

- **修复 v4.2.12 升级后 Token 统计报 `no such column: hour_bucket`**：旧库仍为 `day_bucket` 结构时，`_init_db` 在**迁移旧表之前**就执行了 `CREATE INDEX ... ON llm_usage (hour_bucket)`，旧表尚无该列导致建索引抛错、迁移流程中断，后续查询 hour_bucket 列失败。现调整初始化顺序为「先迁移旧表、再建 hour_bucket 索引」，旧库升级后会自动平滑重建为小时粒度，不再报错。

## v4.2.12

- **修复 Token 趋势图「最后一条像总数」**：`/绘图统计` 与 WebUI「Token 用量」里，今天/近 1 天范围展示的「每日趋势」实际渲染的是小时数据。旧版 `llm_usage` 表按「天」聚合、只记最后一次调用时间，小时趋势用该时间近似归属，导致**一天内的累计用量被整体堆到最后一次调用所在小时**，最后一根柱子虚高、看起来像当日总量。
- **存储改为小时粒度**：`llm_usage` 主键由 `(user_id, scene, model, 日期)` 迁移为 `(user_id, scene, model, 小时)`（`hour_bucket=YYYY-MM-DD HH:00`），新写入按小时落桶。旧数据自动迁移（旧记录按 `updated_at` 所在小时近似归属，每日总量不变）。
- **小时趋势精确化**：`list_hourly` 直接按 `hour_bucket` 分桶，不再用 `updated_at` 近似，一天的用量准确分配到实际发生的各小时。`list_daily` 改按小时桶的日期前缀聚合，每日数值不受影响。
- **明细展示细化**：WebUI Token 明细由「日期」粒度细化为「时间」（小时）粒度，字段 `hour_bucket`（`YYYY-MM-DD HH:00`）。

## v4.2.11

- **修复 WebUI 保存/新增/LoRA 报错**：`Failed to execute 'postMessage' on 'Window': [object Object] could not be cloned`。根因是前端把 Vue 响应式 Proxy 对象直接作为 body 传给 astrbot 的 `apiPost`，而 `postMessage` 走结构化克隆、无法克隆 Proxy。现已在 `bridge.ts` 的请求层统一做深拷贝（`JSON.parse(JSON.stringify(...))`），从源头剥掉 Proxy，覆盖所有页面的保存/新增/删除/上传封面等调用点。

## v4.2.10

- **优化 `/绘图状态` 延迟测量口径**：`probe()` 改为「预热 + 正式测量」两段式——先发一次请求完成建连/DNS/TLS 握手（不计时），再用同一连接池内第二次请求的耗时作为 HTTP 往返延迟，避免把握手/建连开销误报成高延迟。
- **缩短探测超时**：状态指令整体超时由 20s 收到 15s，探测用独立的 8s 短超时，服务器不可达时更快返回、不会干等。
- **输出口径更正**：状态展示由「延迟」改为「HTTP 往返」，该值反映的是网络往返 + 服务器响应时间，避免与纯网络延迟混淆。

## v4.2.9

- **修复 `/绘图状态` 探测兼容性**：`system_stats` 在部分 ComfyUI/中转站上返回 404。连通性与延迟探测改为访问根路径 `/`（任何 ComfyUI 均存在），只检查 HTTP 2xx 不解析内容；队列状态仍优先查询 `/queue`，不可用时回退本地队列近似。

## v4.2.8

- **优化 `/绘图状态` 探测与展示**：
  - 不再请求 `system_stats`：改为用 `/queue` 一次请求同时测得连通性、延迟与队列状态，更轻量。
  - 只探测「使用中」（已启用）的服务器；展示不暴露服务器名称与 IP 地址，统一以「服务器 N」称呼。

## v4.2.7

- **`/绘图统计` Token 用量友好化**：今日 Token 用量改用 `K/M/B` 单位展示（如 `12.3K`、`1.23M`），与 WebUI 前端口径一致。

## v4.2.6

- **修复 `/绘图统计` 工作流统计口径**：工作流出图数量与平均耗时原按「全部历史」统计，现改为按「今日」统计（时间范围与今日出图数量一致）。
- **工作流统计改为前 5 名**：`/绘图统计` 中热门工作流出图从 3 个扩展为最多 5 个，README 描述同步更新。

## v4.2.5

- **README 指令表格化**：将「指令」「中文绘图指令」「图片画廊 /gallery」等指令说明统一改为表格形式展示，并补录 v4.2.4 新增的 `/绘图统计`、`/绘图状态` 两个指令。

## v4.2.4

- **新增 `/绘图统计` 指令**：返回累计出图数量、今日出图数量、今日 Token 用量，以及出图最多的前 5 个工作流的出图数量与平均耗时。
- **新增 `/绘图状态` 指令**：逐台返回绘图服务器连通情况（延迟 ms）、正在出图还是空闲、队列数量。优先读取 ComfyUI `/queue` 实时队列，接口不可用时回退本地排队队列近似。
- ComfyUI 客户端新增 `ping()`（连通性 + 延迟探测）与 `get_queue()`（实时队列查询）方法。

## v4.2.3

- **默认打开新版 WebUI**：此前 AstrBot 按 `pages/` 目录扫描顺序决定默认入口，旧版目录 `anima-console` 字典序在新版 `anima-console-vue` 之前，导致点进 WebUI 默认进旧版。已将旧版目录重命名为 `anima-console-vue-legacy`（字典序排在新版之后），并同步更新 `metadata.yaml` pages 名称与打包脚本路径，现无论 AstrBot 按目录顺序还是 metadata 顺序，默认入口都是新版「Anima 控制台」。旧版仍保留在页面列表中可回退。

## v4.2.2

- **大图查看器点击空白处即可关闭**：此前关闭点击只在遮罩层最外层 `.self` 上监听，但内容区 100% 铺满遮罩导致几乎无法命中；现图片四周留白、图片区及遮罩均可点击关闭，图片/信息面板内点击不误关。
- **大图加载提速（局域网本地仍偏慢的根因修复）**：大图走 AstrBot 桥接 JSON 需 base64 内联，体积膨胀且串行，瓶颈在客户端数据流而非网络。
  - 图生图时主图与参考图由「串行等待」改为**并行加载**（`Promise.all`）。
  - 主图限制 `size=1400`、参考图 `size=900`（后端转 data URL 时缩小），显著减小 base64 体积、加快生成与传输。

## v4.2.1

- **主题与 AstrBot 联动**：插件页面的深色/浅色模式现跟随 AstrBot 控制台主题自动切换。
  - 深色触发从仅 `html.dark` 改为同时兼容 AstrBot 维护的 `html[data-theme="dark"]`。
  - `useTheme` 初始读取 AstrBot context.isDark（或 `html[data-theme]`），并新增 `initThemeBridge`：通过 `bridge.onContext` + MutationObserver 监听 `html` 的 `data-theme`/`class` 变化，AstrBot 切换主题时插件页面（含 Naive UI、面板、图表）即时联动。
  - 面积图同样监听 `data-theme`/`class` 变化，切换主题时重算配色。

## v4.2.0

- **修复深色主题切换无效**：此前 `toggleDark` 只翻转了 `isDark` 状态（驱动 Naive UI 组件），但从未给 `<html>` 添加 `dark` class，导致页面背景、文字及依赖 CSS 变量（`--bg-body`/`--bg-panel`/`--text-*` 等）的自定义样式（面板、图表等）始终停留在浅色。现 `useTheme` 在初始化与切换时同步 `document.documentElement.classList.toggle("dark")`，深色模式整体生效。
- **面积图颜色跟随主题**：`AreaChart` 通过 MutationObserver 监听 `<html>` 的 `class` 变化，主题切换时重算图表配色（曲线/网格/文字/峰值标签等），不再停留在旧主题色。

## v4.1.10

- **Token 数值单位改为 K/M/B**：Token 计量单位统一用业界标准 `K`（千）、`M`（百万）、`B`（十亿），如 `1.2K`、`123.5K`、`3.4M`，替代此前的 `万`/`亿` 中文单位，更符合 token 场景习惯。

## v4.1.9

- **Token 用量数值友好化**：汇总卡片、各表格（场景/模型/用户/明细）的 token 数值及趋势图 Y 轴/峰值标签加单位友好展示，不再被长数字撑爆布局；调用次数保留千分位显示。

## v4.1.8

- **修复 Token 页「每日 Token 消耗趋势」显示为空**：后端每日数据字段为 `total`（`llm_usage` 表按日聚合），前端此前只读 `tokens`/`total_tokens` 导致 Y 值恒为 0、曲线画不出来。现改为兼容 `total`/`tokens`/`total_tokens`，每日趋势恢复正常。

## v4.1.7

- **面积图改进（统计/Token 页）**：
  - 图表占满容器宽度，并随窗口/容器尺寸变化（ResizeObserver + window.resize 兜底）自动重算布局，不再留白。
  - 修复时间刻度重复拼出秒数：近一天/今日趋势的后端已返回 `HH:00`，此前前端又补 `:00` 变成 `HH:00:00`，现按 `HH:mm` 展示。
  - 修复 Token 页「每日趋势」X 轴标签为空：改用后端 `day_bucket`（`YYYY-MM-DD`）作为日期标签。
  - 增大顶部留白，避免峰值标签与 hover 提示被容器裁切遮挡。

## v4.1.6

- **出图记录分页器默认每页 10 条**：此前默认 40 条，改为 10 条，浏览更清晰，分页器依旧支持 10/20/24/40/60/100 自由切换。

## v4.1.5

- **图表彻底改用手写 SVG，移除 VChart**：VChart/ECharts 核心引擎在 AstrBot 沙箱 iframe 下依赖受限的 Canvas 量字 API（`getContext('2d')`、`document.fonts` 等），即便 `renderMode:'svg'` 也无法根治 init 失败。本次新建手写 `AreaChart.vue`（平滑贝塞尔曲线 + 渐变填充 + 光晕 + 网格 + hover 提示 + 峰值标签，观感接近 VChart），统计页「近一天生图数量」与 Token 页趋势图全面替换。
- **构建体积大幅下降**：移除 `@visactor/vchart` 依赖后单文件产物从约 4MB 降至约 1.58MB（gzip 436KB），图表渲染 100% 依赖基础 DOM/SVG API，在沙箱 iframe 下绝对可靠。

## v4.1.4

- **图表仍未显示问题再次修复**：VChart 面积图改用参考最简 spec（仅类型+数据+字段，去掉可能引发 init 失败的复杂配置），并强制 `renderMode: 'svg'`（SVG 渲染），避开 AstrBot 沙箱 iframe 下 Canvas 渲染受限导致图表空白的问题。统计页「近一天生图数量」与 Token 页趋势图现可渲染。
- **修复统计页「今天」范围与「全部」相同**：前端把「今天」的 `days` 参数误传为 `"0"`，而后端映射字典的键是 `"today"`，导致 `"0"` 匹配失败回退为全部。已改为传 `"today"`，今天统计正确生效。

## v4.1.3

- **修复新版 WebUI 图表初始化崩溃**：VChart 面积图此前使用顶层 `area/line/point` 配置导致 `init chart fail`，并因初始化失败后内部 chart 为 `undefined` 触发 `Cannot read properties of undefined (reading 'updateSpec')`。
  - 改用 VChart 参考推荐的 `series` 数组 + `curveType` 平滑曲线写法（面积图/Token 趋势图），spec 更规范、初始化稳定。
  - VChart 组件加固：`renderAsync` 的异步 init 错误被捕获，避免 unhandled rejection；init 失败后不再反复重试刷屏；spec 变化时重置失败标记允许重新初始化。
  - 统计页「近一天生图数量」与 Token 页「每日 Token 消耗趋势」面积图现可正常渲染。

## v4.1.2

- **新版 WebUI 多项修复与优化**：
  - **大图收藏按钮清晰化**：收藏按钮改为自定义金色样式（未收藏描边半透明、已收藏金色实底），在全屏深色弹窗中清晰可辨。
  - **分页器每页数量选项扩充**：新增 10、24 选项（`[10, 20, 24, 40, 60, 100]`）。
  - **图库顶部统计美化**：统计卡改为带图标（🖼️ 图片总数 / ⭐ 收藏数 / 💾 总大小 / 🗑️ 回收站）+ 渐变圆底 + 大数字的卡片式设计。
  - **生图限额展示更清晰**：区分「未单独配置（显示 全局）」与「配置为不限（显示 不限）」，不再把未配置误显为"不限"。
  - **Token 用量统计修复**：修正汇总卡片与各表格列的字段名以匹配后端（`total`/`input_other`/`input_cached`/`output`/`call_count`），此前字段名不匹配导致统计看起来全为空；默认时间范围改为「近 1 天」。
  - **图表显示健壮性增强**：VChart 在 spec 变化时重建图表（此前仅 updateSpec 可能不生效），配合 ResizeObserver 确保面积图在统计/Token 页正常显示。

## v4.1.1

- **新版 WebUI 整体视觉改为萌系粉色风格（契合插件「萌绘」）**：
  - 主题色从紫色 `#7c4dff` 全面改为萌系樱花粉 `#ff8fb3`，覆盖 Naive UI 主题、CSS 变量、滚动条、图表（面积图/折线/排行色）、图生图徽标、品牌 Logo。
  - 品牌标题由「Anima 控制台」改为「**萌绘控制台**」，Logo 改为粉色渐变圆底 + 渐变字，整体更圆润、更萌。
- **分页器增强**：新增统一 `Pager` 组件（显示总条数 + 每页数量选择 + 页码跳转输入框），图库与出图记录使用。
- **图库类型徽标修正 + 美化**：类型判断改为按 `is_img2img`/`ref_sha256` 正确区分（此前图生图成品误显示为文生图）；徽标改为分类型配色的圆角渐变标签。
- **图库缩略图放大**：网格列宽加大、图片比例改为 3:4（与 LoRA 封面一致）。
- **图表渲染健壮性**：VChart 组件加 `ResizeObserver` 与容器尺寸检查，侧栏折叠/窗口缩放/布局就绪后自动重建图表，解决图表不显示。
- **缩略图加载提速**：后端缩略图生成加内存 LRU 缓存（512 条），避免每次请求重复读盘 + Pillow 缩放 + base64，图库/出图记录缩略图显著加快。

## v4.1.0

- **新版 WebUI 多项体验修复与增强**：
  - **图生图大图并排**：大图接口默认将图片限制在 1600px 内转 data URL，图生图「参考图 + 结果图」并排能快速加载显示，不再因两张原图 base64 过大而加载慢/超时。
  - **图库缩略图加载优化**：缩略图改为小尺寸并发预取，加载更快。
  - **图库统计修复**：修正前端读取的统计字段名（`total/starred/size_mb/trash_count`），图库统计卡正确显示。
  - **图库新增用户筛选**：可按用户昵称或 QQ 号筛选图片（后端 `gallery/search` 新增 `user` 参数，`search`/`count_search` 支持按 `user_id/user_name` 模糊匹配）。
  - **图表修复**：VChart 组件修复「数据异步到达时 chart 未创建导致图表不渲染」的问题，统计/Token 页面积图正常显示。
  - **布局全宽**：去掉各页面 `max-width` 限制，内容占满可用宽度，不再右侧大面积留白。
  - **大图查看器按钮组件化**：操作按钮改用 Naive UI `n-button`，与整体 UI 一致。

## v4.0.10

- **新版 WebUI 图库与大图查看重构**：
  - **新增全屏大图查看器组件 `ImageViewer`**：半透明蒙层 + 图生图「参考图 + 结果图」并排展示（各占一半、带标签），右侧信息面板展示 SHA/类型/工作流/尺寸/大小/耗时/出图时间/用户/Seed/Denoise/使用次数/提示词（提示词可独立滚动），支持收藏/删除/恢复/彻底删除操作，深色适配。
  - **图库改为缩略图网格**：每页缩略图从 40 张减到 20 张，与出图记录一致；点击缩略图才打开大图查看器看原图（原图经 bridge 拉取，清晰）。
  - **出图记录展示图生图**：缩略图左上角标注「图生图」徽标（记录 `is_img2img` 或存在参考图时显示）；点击缩略图打开大图查看器，图生图时并排展示参考图与结果图，与旧版体验一致。

## v4.0.9

- **修复新版 WebUI 三处数据展示问题**：
  - **出图记录预览不显示图片**：缩略图缓存从普通 `Map` 改为响应式对象（`reactive`），并在加载列表时主动预取本页缩略图；拉取成功后自动触发表格重新渲染，图片正常显示。
  - **图库无内容**：GET 请求的参数序列化会 `String(undefined)` 变成 `"undefined"` 字符串，当「类型」为空时把 `type=undefined` 传给后端，导致检索条件错误、匹配不到任何图。已修复 `apiGet`：过滤掉 `undefined / null / 空串` 参数，类型为空时不再传 `type`，图库正常检索。
  - **限额编辑弹窗不展示用户限额数据**：改用 `NInputNumber` 的 `default-value`（非受控）确保每次打开弹窗都能正确展示该用户的限额初始值，并统一处理 `null / undefined / 非法值` 为 `-1`（不限）。

## v4.0.8

- **修复新版 WebUI 滚动区域不精确（底部分页器仍需滚动才可见）**：
  - **外壳改为纯 flex 布局**：不再依赖 Naive UI `n-layout` 组件，改用纯 `div` + flex 弹性布局；内容区用 `flex:1 + min-height:0 + overflow:hidden` 精确填满顶部标题栏以下全部空间，彻底移除 `calc(100vh)` 手算高度（此前因手算偏差导致内容高出视口、分页器需滚动才可见）。
  - **出图记录改为手写 tab + flex 布局**：弃用 `n-tabs`（其内部 DOM 使高度控制不可靠），改为按钮切换 + 两个独立面板，面板用 flex 占满剩余空间；表格用 `flex-height` 使列表内部滚动、底部工具栏与分页器固定可见。
  - **限额用户表格**同样改用 `flex-height`，列表内部滚动、顶部配置区固定。

## v4.0.7

- **新版 WebUI 整体布局改为「标题固定 + 内容滚动」**：内容区固定高度、不再整页滚动，每个页面头部标题固定可见；有分页器的页面（出图记录、图库）底部工具栏与分页器固定可见。
  - 出图记录：表格设 `max-height` 内部滚动，页面顶部标题与底部工具栏/分页器固定不动。
  - 图库：图片网格区独立滚动，顶部搜索栏/统计与底部翻页器固定。
  - 限额：全局配置区固定，用户表格内部滚动。
  - 配置 / 统计 / Token / 工作流 / LoRA：内容区内部滚动，头部标题固定。
  - 整体外壳（App）：侧边栏与顶部标题栏固定，内容区 `overflow:hidden`，滚动完全交由各页面内部管理。

## v4.0.6

- **修复新版 WebUI 侧边栏菜单显示渲染函数源码**：侧边栏每个菜单项图标定义错误——`iconSvg` 返回的是「返回 VNode 的函数」，而 `icon` 配置里又包了一层函数，导致 Naive UI 拿到的是函数而非 VNode，把 `()=>v("span",...)` 这种函数源码当文本显示。改为 `iconSvg` 直接返回 VNode，菜单图标正常渲染。

## v4.0.5

- **修复新版 WebUI 样式失效（侧边栏等 CSS 代码显示出来）**：部分 AstrBot 版本下，页面 `<link>` 引用的独立 CSS 文件无法被正确加载/应用，导致侧边栏等区域样式丢失、看起来像「样式代码显示出来」。改为把全部 CSS 通过 `vite-plugin-css-injected-by-js` **内联进 JS**（构建产物收敛为单个 `index.js`，样式由 JS 运行时注入 `<style>`），页面只依赖单个 JS 资源、不再有独立 CSS 文件，彻底绕开 `<link>` 加载问题。
- **出图记录列表改为表格内部滚动**：出图记录表格设固定 `max-height`，列表在表格内滚动，页面顶部标题与底部工具栏/分页器固定可见，不再整页滚动。运行日志查看器同样改为固定高度内部滚动。
- **工作流 / LoRA 封面图比例改为 3:4**：与旧版一致，封面不再被固定高度拉伸变形。
- **封面点击可看大图**：点击工作流/LoRA 封面改为在弹窗中显示大图预览（改用 `n-modal`，避免沙箱 iframe 下 `window.open(dataURL)` 被拦截导致无法查看）。

## v4.0.4

- **修复新版 WebUI 打开后空白（Naive UI provider 未就绪导致崩溃）**：v4.0.3 的单文件构建能正常加载 JS 了，但页面仍空白——根因是 `App.vue`（新版控制台根组件）在自身 `setup` 阶段调用了 `useMessage()`，而 App 是 `<n-message-provider>` 的祖先组件、provider 尚未挂载，导致「No outer <n-message-provider/>」错误，整个应用启动即崩溃。
  - 移除 `App.vue` setup 里的 `useMessage()`（App 自身不用弹消息，只负责分发全局刷新事件）；各功能 View 是 provider 的后代，其中的 `useMessage()`/`useDialog()` 正常可用。
  - 顺带清理 `GalleryView` 中一个多余的 `useMessage as _um` 导入。

## v4.0.3

- **修复新版 WebUI 在 AstrBot 里打开空白的问题**：v4.0.0 的新版控制台（`anima-console-vue`）在部分 AstrBot 版本中无法加载——构建产物为多个 JS chunk 且存在跨 chunk 的 `import`，而运行中的 AstrBot 的页面服务无法把动态 chunk 重写为带 `asset_token` 的地址，导致 `assets/*.js` 以无 token 的相对路径请求被 401 拒绝、CORS 拦截，页面空白。
  - 改为**单文件构建**：Vite 配置 `inlineDynamicImports: true` + 关闭 `manualChunks` 分包 + `cssCodeSplit: false`，且路由从懒加载（`import()`）改为静态 `import`。
  - 产物收敛为单个 `assets/index-*.js` + 单个 `assets/style-*.css`，入口 `index.html` 直接引用，AstrBot 只需重写一次入口资源即可全部加载，兼容所有 AstrBot 版本（与旧版原生 JS 页面加载方式一致）。
  - 产物体积约 2.6 MB（gzip 705 KB），对控制台可接受。

## v4.0.2

- **修复多轮改图误用「上次生成的图」当参考图的问题**：用户先发原图让 AI 改图（生成结果图），之后再说「再改一下/重新改」（不再发原图）时，AI 常把**自己上次生成的结果图**当参考图，导致改出来的图基于错误的底图。
  - **提示词引导**：增强 `comfyui_draw` 与 `comfyui_img2img` 两个工具的说明，明确「参考图 = 用户自己发的那张原图，AI 生成的结果图不是参考图」；用户说「重新改/再改一下/继续改这张图」时应回到最初用户发的那张原图，找不到就提示重发图，不要擅自用最近一次生成的图顶替；仅当用户明确引用刚生成的图做二次加工时才允许用 AI 生成图。
  - **会话原图记忆兜底**：新增会话级「最近一次图生图使用的用户原图」记忆（`g_session_i2i_ref`）。当多轮改图、参考图未进入当前事件时，兜底取图优先级改为：上次图生图原图 → 最近收到的用户图 → 用户历史图 → 最近生成图（最后兜底），避免优先误用 AI 生成的结果图。

## v4.0.1

- **修复图生图误用文生图工作流的问题**：AI 对话走 `comfyui_draw` 工具做图生图时，LLM 常把「文生图工作流名」（如"动漫"）填进 `workflow` 参数，而 `img2img_workflow` 留空，导致插件用没有 `LoadImage` 图加载节点的文生图工作流做图生图而报错「工作流没有 LoadImage 类节点」。
  - **提示词引导**：增强 `comfyui_draw` 工具的说明，明确要求图生图时工作流应填 `img2img_workflow`（而非 `workflow`），调用前先查 `comfyui_workflows` 确认哪个工作流「支持图生图」，优先选名称含「图生图」的，不确定就留空用默认图生图工作流。
  - **代码兜底**：即便 LLM 仍填错，`llm_draw` 会判断 LLM 指定的工作流是否配置了 `image_node`（具备图生图能力）；若只是文生图工作流，则自动回退到配置的「默认图生图工作流」（按风格优先级选择），不再直接硬用文生图工作流。

## v4.0.0

- **WebUI 控制台全新重写为 Vue3 + Naive UI + VChart**：
  - 新增 `pages/anima-console-vue/` 新版控制台（Vue3 + Vite + TypeScript），作为默认主入口「Anima 控制台」；旧版 `pages/anima-console/` 保留并标注「(旧版)」，可随时切换回退。
  - 8 个模块全部用 Naive UI 组件重写：配置（基于 `_conf_schema.json` 的 schema 动态渲染，含服务器/工作流/LoRA 模板列表、对象嵌套、滑块/下拉/多行等字段类型）、出图记录/运行日志、生图统计（排行 + 面积图）、工作流卡片、LoRA 卡片、图库（网格 + 详情弹窗 + 回收站 + 收藏/删除/恢复/彻底删除 + 数据库备份）、生图限额、Token 用量（汇总卡片 + 面积图 + 多张明细表）。
  - 图表用 **VChart**（`@visactor/vchart`）自封装 Vue 组件替代旧版手写 SVG 面积图，深色模式自动适配。
  - 深色模式跟随 AstrBot 桥接 context（`isDark`），顶栏可手动切换，Naive UI 主题与 VChart 主题联动。
  - 后端 `webui_api.py` 的 30 个接口零改动，新版前端原样复用 bridge 通信。
- **前端工程化**：新增 `webui-src/`（Vue3 npm 子项目）与 `build_webui.ps1` 构建脚本；`vite build` 产物输出到 `pages/anima-console-vue/`（hash 路由、相对路径资源，适配 AstrBot 静态资源重写）。
- `metadata.yaml` pages 列表调整：新版 `anima-console-vue`（Anima 控制台）排第一作默认入口，旧版 `anima-console`（Anima 控制台 (旧版)）排第二。

## v3.8.17

- **修复 Token 统计页出现两个「近 1 天」按钮**：v3.8.16 在调整默认范围为近 1 天时，HTML 里误插入了重复的「近 1 天」按钮（一个无 `data-active`、一个带 `data-active`）。现删除重复项，保留带默认激活的「近 1 天」按钮。

## v3.8.16

- **修正 Token 趋势图「今天」与「近 1 天」的范围，并调整默认范围为近 1 天**：
  - 此前两者都统一按近 24 小时展示，导致「今天」在非 0 点查看时会混入昨天的时段。现区分：
    - **今天**：从今天 0 点的整点起，覆盖今天已过去的各小时（`list_hourly(since_day_start=True)`）。
    - **近 1 天**：过去 24 小时滚动窗口（`list_hourly(hours=24)`），跨昨天。
  - 后端 `token_summary` 新增 `scope` 参数识别范围；前端 `loadToken` 传 `scope=tokenScope`。
  - **默认展示范围由「近 30 天」改为「近 1 天」**（HTML 默认激活 + 前端初始 `tokenScope` 同步调整）。

## v3.8.15

- **Token 统计页多项增强与调整**：
  - **用户排行展示用户名**：`token_store` 表新增 `user_name` 列（含旧库迁移），记录每次调用时的用户名；用户 Token 排行改为「用户 / ID」双列展示，同名用户一眼可辨，合并行可展开查看全部 ID。
  - **用户排行新增「合并插件记录」开关**：与生图统计一致，开启后把 PrivateCompanion 等插件来源的分散记录合并为一条（ID 逗号拼接、token/次数求和），关闭恢复按用户 ID 分组；WebUI 顶部范围行加入该开关。
  - **趋势图「今天 / 近 1 天」按小时（HH:mm）展示**：新增 `token_store.list_hourly`（按 updated_at 逐小时近似聚合），前端在「今天 / 近 1 天」范围用小时粒度渲染 X 轴与悬浮提示，其余范围仍按天（MM-DD）。
  - **屏蔽 Token 重置功能**：移除用户行「重置」按钮与顶部「重置全部」按钮及对应交互，Token 统计页改为只读，避免误删统计记录（后端 `token/reset` 接口保留）。

## v3.8.14

- **修复「画图对话」token 记录检测不到模型**：v3.8.13 新增的画图主对话 token 统计，当初 model 记的是空串，而 WebUI「按所用 LLM 模型」汇总会过滤 `model=''` 的行，导致画图对话那几笔记录按场景能看见、按模型却找不到。现修复：
  - 记录时从 AstrBot「当前正在使用」的对话 provider 取 model（provider id）——画图工具被调用那一刻（`on_using_llm_tool`）就缓存到会话标记里，`on_llm_response` 记录时优先用缓存值，取不到才回退运行时当前 provider。
  - 因此「画图对话」场景现在也能正确显示所用的 LLM 模型，模型汇总/模型对比不再漏掉画图主对话消耗。

## v3.8.13

- **新增「用户对话触发画图」的 token 用量统计**：此前 token 统计只覆盖插件自发起的辅助 LLM 调用（翻译/改写/参数提取），用户在 AI 对话里说「画一张小女孩」这类进入 LLM Agent 流程的主对话调用发生在 AstrBot 核心层、插件拿不到 usage，故统计不到。现新增：
  - 新增 `filter.on_llm_response` 钩子（agent 结束时广播最终 LLM 响应的 usage），配合 `on_using_llm_tool` 的「画图会话」标记，把用户通过对话触发画图的**主对话 LLM 消耗**计入 token 统计，场景标记为「画图对话」（`scene=agent_draw`）。
  - 新增 `filter.on_agent_done` 钩子清除会话标记，避免后续普通对话被误计入。
  - WebUI Token 页「按调用场景」新增「画图对话」分类标签。
  - 说明：AstrBot 的 `on_llm_response` 只在 agent 结束广播一次，故记录的是画图收尾总结那次（input 含完整上下文、消耗大头）；触发工具意图那次属中间调用，AstrBot 不回调，无法单独记录——属插件架构边界，已优于原先「完全统计不到」。

## v3.8.12

- **更名插件展示名为「ComfyUI萌绘」**：将 `metadata.yaml` 中的 `display_name` 从 `ComfyUI 绘图 (Anima)` 改为 `ComfyUI萌绘`，更简洁、有记忆点，且不再局限于二次元，契合插件多工作流/多风格的定位。仅影响 UI 展示，插件 id、数据目录、指令、日志命名均不受影响。

## v3.8.11

- **更换插件图标 `logo.png`**：将默认生成的图标替换为用户提供的自绘图标（白发动漫少女 + 画板 + 调色板 + 星星，深紫底）。

## v3.8.10

- **新增插件图标 `logo.png`**：插件根目录新增可爱少女 + 画板 + 魔法画笔的方形图标（512x512，312 KB），深紫底色突出"ComfyUI 绘图"主题。AstrBot 启动时会自动识别并显示在插件列表。`build_zip.ps1` 同步纳入打包。

## v3.8.9

- **修复中文绘图指令误报「找不到工作流」**：此前 `绘图 一个女孩`、`画 一个女孩` 等指令会把首 token（如"一个女孩"）误判为工作流名去校验，长度 ≤10 且不是已知工作流时直接报错，与文档不符。现已修复：
  - `绘图 / 绘画 / 生图 / 画图 / 作画 / 画画` 语义明确为「用默认工作流」，整句一律当提示词，**不再解析工作流名**（如 `/绘图 一个女孩` 正常出图）。
  - `画` 触发词下工作流名可选：仅当首 token 命中已知工作流才作为工作流名（`/画 真人 一个女孩`），未命中则视为提示词用默认工作流（`/画 一个女孩` 正常出图），不再误报。

## v3.8.8

- **修复 C 站下载封面图模糊**：此前直接下载 C 站 API 返回的 `images[].url`，该 URL 是**压缩缩略图**（形如 `.../width=450/xxx.jpeg`，只有几百像素宽），所以封面看着很糊。现改为把 URL 里的 `/width=NNN/` 段替换为 `/width=original/` 获取**原始分辨率原图**；若 `width=original` 请求失败（个别图源不支持），自动回退到原 URL，保证不丢图。

## v3.8.7

- **修复封面大图全屏查看两个问题**：
  - 图片未真正放大到全屏：此前 `img` 用 `width:auto;height:auto`，原始尺寸小于视口时不会拉伸。现改为 `width:100vw;height:100vh` + `object-fit:contain`，始终铺满视口且等比不变形。
  - 点击图片外空白处不关闭：此前弹窗内 `form` 填满整个 dialog，点击空白时事件目标是 `form` 而非 dialog，关闭判断失效。现同时判断点击到 form 背景即关闭。

## v3.8.6

- **Token 用量页升级可视化**：
  - 时间范围由下拉框改为按钮组，新增「今天 / 近 1 天 / 近 3 天 / 近 30 天 / 全部」，保留近 7 天 / 近 90 天。
  - 新增**每日 Token 消耗趋势面积图**（SVG 折线 + 渐变填充，数据点悬浮显示数量）。
  - 新增**按 LLM 模型汇总**（非缓存输入 / 缓存命中 / 输出 / 合计 / 调用次数 / 占比），一眼看出各模型消耗。
  - 调用场景、用户排行、模型汇总均加**进度条占比对比**；明细表保留。
  - 后端 `token_store` 新增 `list_daily`（按日期聚合趋势，有限窗口自动补全空日期、全部历史不补全）与 `list_models`（按模型聚合）。

## v3.8.5

- **新增 LLM token 用量统计**：统计插件自发起的辅助 LLM 调用（翻译 / 动漫改写 / 写实清理 / 参数提取）的 token 消耗，写入独立 `llm_token.db`，在 WebUI 新增「Token」页查看。
  - 记录字段：非缓存输入（`input_other`）、**缓存命中**（`input_cached`）、输出（`output`）、合计（`total`）、调用次数、所用模型；按 `(用户, 场景, 模型, 日期)` 聚合，跨天自动 rollover，避免表无限膨胀。
  - 新增 `token_store.py`（独立 `llm_token.db`，仿 `quota_store.py` 模式），新增配置 `llm_token_stats`（默认开启）。
  - WebUI「Token」页：汇总卡片 + 按场景分类 + 用户排行 + 明细表，支持按近 7/30/90/365 天切换，可重置单个用户或全部。仅 WebUI 管理员可见。
  - **统计边界说明**：用户在 AI 对话里触发画图那一次主对话调用发生在 AstrBot 核心层，插件拿不到 usage，**不计入**本统计。

## v3.8.4

- **LoRA / 工作流封面大图支持全屏查看**：点击封面后弹窗改为铺满整个视口，图片 `object-fit: contain` 自适应全屏完整展示（不变形），点击图片或背景关闭。此前为 92vw/88vh 的局部弹窗，图较小。

## v3.8.3

- **WebUI 新增的 LoRA / 工作流排在最前**：新增条目由追加到末尾改为插入到列表最前，保存后自动显示在最上面，方便查看最近新增的配置。

## v3.8.2

- **优化 WebUI 封面图加载，保存/重渲染不再反复请求所有图片**：此前每次新增/编辑/删除 LoRA 或工作流后，都会整体重渲染列表，且每个封面图都重新 `apiGet("lora/image")`，导致所有图片重新加载。现为封面 URL 加前端缓存（`coverCache`）：重渲染时命中缓存的封面直接复用，不再发请求；只有首次才请求后端。覆盖 LoRA 列表、工作流列表、封面选择弹窗等场景。

## v3.8.1

- **修复 LoRA 未配置权重（空字符串）导致生图报错**：当 LoRA 的 `weight` 是空字符串 `''` 时，`float('')` 抛 `ValueError: could not convert string to float`，生图直接失败。现新增 `_safe_lora_weight` 安全解析：空字符串/缺失/非法值统一回退默认权重 **1.0**（NaN 也过滤），已覆盖全局 LoRA 库补全、工作流合并等多处读取权重的地方。
- **新增 LoRA 时自动填充权重 1**：WebUI 新增 LoRA 时默认权重填 `1`（此前为空，需手动填），避免漏填导致空字符串报错。

## v3.8.0

- **新增「仅在排队时发送队列提示」配置**：`queue_hint_only_when_queued`（默认开启）。开启后，只有前面有生图任务（排队中，`ahead>0`）时才发「前面还有 N 个」提示；前面无排队时不发提示（静默等待出图）。关闭则保持原行为（无排队也发「稍等，马上来」）。需 `return_queue_position` 开启才生效。

## v3.7.10

- **真人/写实工作流被第三方插件调用时也用 LLM 清理提示词**：此前只有动漫（Anima）工作流在第三方插件调用时会走 LLM 改写；真人工作流会把夹带结构标记（`[User image request]`、`[Scene, style and final preset]`、`[section compacted]`、`Avoid ...` 等）且中英混杂的描述原样传给模型。现新增 `_rewrite_to_real_llm`：真人工作流 + 第三方插件调用（`source` 非空）时，用 LLM 去掉结构标记、统一为连贯的中文写实提示词、保留写实/摄影风格（8K、胶片颗粒、35mm、浅景深等）。原生调用不受影响。复用 `llm_rewrite_timeout` 超时保护，失败回退保留原提示词。

## v3.7.9

- **修复动漫工作流出图却有写实感**：第三方插件调用 Anima 工作流时，LLM 改写提示词的 prompt 未明确「动漫/二次元风格」约束，导致把原文的『真实摄影、手机拍照、胶片颗粒、35mm、浅景深』等写实元素原样转成 `photo / candid photography / film grain / 35mm / realistic` 等写实标签，与动漫工作流冲突、把模型往写实方向带。现已强化 LLM 改写 prompt：明确输出必须保持动漫风格，并**禁止输出写实/摄影类标签**，即使原文如此描述也要忽略或转成动漫等价表达（如 detail, clean lineart, cel shading）。原文描述的『真人/摄影』场景统一用动漫风格标签表达。

## v3.7.8

- **修复第三方插件调用 Anima 工作流时生图卡死**：v3.7.7 引入的 LLM 改写提示词在 `_do_draw` 主流程里同步 `await llm_generate`，且无超时保护。当 `translate_llm_model` 留空走默认对话模型、而默认模型未配好或 LLM 服务无响应时，`text_chat` 会挂起导致整个生图流程卡死。
  - 给 LLM 改写（`_rewrite_to_anima_llm`）与 LLM 翻译（`_translate_llm`）统一加 `asyncio.wait_for` 超时保护，默认 60s，超时自动回退保留原提示词，不再卡死。
  - 新增配置项 `llm_rewrite_timeout`（秒，默认 60），可调 LLM 等待上限。
  - 调用点本就有 try/except 兜底（LLM 失败保留原提示词），加超时后彻底避免挂起。

## v3.7.7

- **第三方插件调用 Anima 工作流时改用 LLM 改写提示词**：当其他插件（如伴侣插件，`source` 非空）调用 `comfyui_draw` / `comfyui_img2img` 且最终工作流为 Anima（`is_anima=true`）时，插件不再用 api/danbooru 翻译破坏结构，而是让 LLM 理解传入的描述并改写为纯英文 Anima 生图提示词。原生调用（`source` 为空）仍维持原「仅翻译中文片段」逻辑。LLM 用 `translate_llm_model`（留空走默认对话模型），失败时回退保留原提示词。

## v3.7.6

- **优化 WebUI 分页器**：出图记录与图库两处的分页器由「上一页/下一页」升级为完整分页控件：**首页、上一页、页码列表（当前页高亮、多页自动省略号）、下一页、末页、以及跳转到指定页**（输入页码回车或点「跳转」）。分页算法最多显示 7 个页码、当前页居中。

## v3.7.5

- **修复 WebUI 工作流编辑弹窗缺少「默认尺寸」字段**：此前编辑工作流时无法看到/设置默认宽度与默认高度。现已在编辑弹窗的「分辨率节点 / 宽度字段 / 高度字段」之后补充「默认宽度」「默认高度」两个输入框。

## v3.7.4

- **修复「限额」页不显示用户生图记录**：此前仅在 `draw_limit.enabled` 开启时才记录配额用量，默认关闭时 `quota_usage` 为空，导致限额页提示"暂无生图记录"。现改为**始终记录**每个用户的生图用量（总/小时/天），`enabled` 只控制是否真正拦截生图；限额页因此总能展示用户生图数量。
- **「限额」页新增全局限额编辑**：可直接在限额页编辑全局默认限额（总/小时/天上限、管理员豁免、限制开关）并保存，无需再到配置页查找。新增后端 `quota/save_global`。
- **说明**：限额页的用量来自独立 `quota.db`，**历史图库记录不会自动回填**——修复后需用户再次生图才会开始计入该用户用量。

## v3.7.3

- **新增「每天生图次数限制」**：可限制每个用户每天的生图次数，每天 0 点自动重置。
  - 全局：`draw_limit.max_day`（每天上限，-1 不限）。
  - 按用户：WebUI「限额」页可为单个用户单独配置每天上限（`max_day`），未单独配置回退全局。
  - 每天计数按本地时区 0 点边界自动滚动重置；超限提示「你今天的生图次数已用完，请在每天 0 点后刷新次数再试」。
  - 旧版 `quota.db` 自动升级（补 `day_used`/`day_start`/`max_day` 列），无需手动迁移。
  - WebUI「限额」页新增「当天生图数」「每天上限」两列。

## v3.7.2

- **优化生图限额超限提示文案**：总次数用尽时不再提示「联系管理员」，改为「你的生图次数已用尽，暂时无法继续生图，请稍后再试」。

## v3.7.1

- **优化生图限额超限提示文案**：不再向用户透露具体的上限次数。
  - 总次数用尽：提示「你的生图次数已用尽……请联系管理员重置」，不暴露次数值。
  - 每小时次数用完：提示「……请到 {下个整点 HH:MM} 后再试」，明确告知刷新时间。

## v3.7.0

- **新增「生图次数限制」功能**：可限制每个用户的总生图次数与每小时生图次数。
  - **全局默认**：`draw_limit` 配置块（`enabled` 开关、`max_total` 总次数上限、`max_hour` 每小时上限、`admin_exempt` 管理员是否豁免），`-1` 表示不限制。
  - **按用户覆盖**：在 WebUI「限额」页为单个用户单独配置 `max_total` / `max_hour`；未单独配置的用户自动回退使用全局默认。
  - **计数**：插件自身维护（独立 SQLite `quota.db`，与图库归档解耦），生图成功才计数、失败不占额度。每小时次数按整点小时自动滚动重置。
  - **超限提示**：到达总次数或当前小时上限时，插件会提示用户并拒绝本次生图。
  - **WebUI 新页面「限额」**：表格展示每个用户的用户名、QQ号、总生图数、当前小时生图数、总次数上限、每小时上限；可在线编辑保存单个用户限额、重置单个用户次数、或一键重置全部次数（总次数与小时次数都清零）。
  - **管理员豁免**：配置 `admin_exempt` 后，管理员（`event.is_admin`）不受次数限制。
  - 新增 `quota_store.py` 模块；`build_zip.ps1` 已包含该文件。

## v3.6.3

- **引导 LLM 优先用 Danbooru MCP 工具翻译动漫标签**：在 `comfyui_draw` / `comfyui_img2img` 两个工具的说明中，新增对动漫/二次元工作流的引导——当工具列表里有「Danbooru tag search」类 MCP 工具时，LLM 优先调用它查询/确认标准 Danbooru 标签后再填入 prompt；没有该类工具时才退化为模型自带翻译能力。这是纯提示词层面的"软引导"，无需插件内调用 MCP，也不改任何代码逻辑。

## v3.6.2

- **通用 HTTP 翻译接口支持额外固定参数（`extra_params`）**：此前翻译接口只能把原文放进 `text_field` 一个字段，无法携带接口要求的其他参数（如 DeepL 的 `target_lang`、百度的 `from/to/appid/salt`、自定义接口的 token/固定参数等）。现新增 `translate_api.extra_params`（JSON 字符串），随 POST 请求体或 GET query 一起发送；值里可用 `{text}` 占位符表示原文（例如 `{"q":"{text}","target_lang":"EN"}`），GET 模式同样生效。

## v3.6.1

- **Anima 提示词翻译改为「只翻译中文片段、保留已有英文」**：此前整段中文提示词会被翻译结果整体替换，若提示词混有英文描述会被一起丢掉。现在按逗号切分，仅对含中文的片段调用翻译，已有英文片段原样保留，再按原顺序拼接（尽量保持原格式）。单个片段翻译失败时该片段保留原文，不影响其余片段。
- **WebUI 新增「翻译调试」面板**：在控制台「配置」页底部，可任选 danbooru / llm / api 三种模式，输入一段中文点「测试翻译」，实时返回是否连通、耗时与翻译结果/错误信息。新增后端路由 `/translate/test`，仅做单次调用不改动任何配置。后端 `translate_test(mode, text)` 供调试与脚本复用。

## v3.6.0

- **Anima 工作流提示词翻译支持三种模式（danbooru / llm / api）**：此前中文动漫提示词只能发到 Danbooru 标签服务器翻译。现新增：
  - **LLM 翻译**（`translator_mode=llm`）：用 LLM 把中文描述改写为英文 Danbooru 风格标签。可独立配置 `translate_llm_model`，留空则走 AstrBot 当前默认对话模型。
  - **通用 HTTP 翻译接口**（`translator_mode=api`）：接入任意支持 HTTP 的翻译服务（DeepL、百度翻译、自定义中转等），通过 `translate_api` 配置接口地址、方法、请求头、字段映射（`text_field` / `result_field` / `json_body`）等。
  - **模式选择**：全局 `translator_mode` 三选一；每个 `is_anima` 工作流可用自己的 `translator_mode` 覆盖全局。
  - 新文件 `translate_client.py` 提供通用 HTTP 翻译客户端；新增本地测试 `test_translate_api`。

## v3.5.29

- **修复"伴侣插件文生图被误判成图生图、还从图库扒旧图当参考"**：图生图补图兜底原先用 `is_img2img`（含弱信号）判定，导致调用方（如伴侣）文生图请求只是顺带传了 `img2img_workflow` 就会被错误转为图生图，并从 gallery 历史捞旧图当参考图。现收紧为仅 `strong_img2img`（显式传了 image 或消息里真有图）才进入补图兜底；弱信号直接回退对应风格文生图，不再误中断调用方。

## v3.5.28

- **修复保存配置报错「缺少模板选择 …: 需要 __template_key」**：AstrBot 配置校验要求 template_list（workflows/loras/服务器）每个元素带 `__template_key`，此前自定义弹窗保存的数据缺该字段导致校验失败。前端工作流/LoRA 弹窗保存时自动补 `__template_key`，后端 `save_config` 兜底补齐任意来源的缺失项。

## v3.5.27

- **修复"画真人走动漫工作流"**：未指定工作流时，现在会先按提示词语义自动判断「真人/写实」还是「动漫/二次元」（真人/照片/写实/摄影 vs anime/动漫/二次元/卡通等关键词），命中则选用对应类型的默认工作流（`default_workflow_real` / `default_workflow`，图生图同理用 `default_img2img_workflow_real` / `default_img2img_workflow`）；语义不明才回退到全局 `default_style_priority`。不再出现"说真人却用动漫工作流"。

## v3.5.26

- **完善 comfyui-draw 技能（SKILL.md）**：补齐用户痛点相关规则——铁律 0「必须真调工具禁止只说不动」、默认只画一张、图生图只认本次消息参考图（历史/群聊图不算）、LoRA 查询指引（自己用 comfyui_loras 查，别让用户给确切名字）、群聊/被动场景说明。`comfyui_draw` 工具说明增加一句"详细细则见 comfyui-draw 技能"，引导 LLM 读取技能后再操作。

## v3.5.25

- **修复 comfyui_loras 工具对 LLM 不可用**：工具 docstring 用了「参数：」而非 AstrBot 要求的标准 `Args:` 格式，导致该工具注册时参数 schema 为空、模型看不到/不会调用它（表现为"让它用 LoRA 却要用户给确切名字"）。已改为标准 `Args:` + 类型注释，LLM 现在能正确发现并调用 LoRA 查询工具。

## v3.5.24

- **修复 AI 画图"只说不动"**：`comfyui_draw` 工具说明大幅精简（从 90+ 行压到 ~30 行），核心新增两条强指令：
  - 用户要图时必须**立即调用工具**，禁止只回复"好/马上/快了"而不真正画（不调用工具=没画）。
  - **图生图只认本次消息附带的参考图**，历史/群聊旧图不算——修复"群聊里总是被误判成图生图卡住"。
  - 弱化"必须先查 comfyui_workflows/loras"的强制链：改为"用户给了名字直接用，不确定才查"，修复"让它用 LoRA 却要求用户给确切名字"。

## v3.5.23

- **工作流编辑弹窗补全节点配置**：新增正/负提示词节点、分辨率节点与宽高字段、参考图节点、输出节点、LoRA 主模锚点、工作流 JSON 粘贴等字段。
- **LoRA 编辑弹窗补全预设**：新增提示词预设（`[预设名|提示词]`）与「仅模型」开关（model_only）。

## v3.5.22

- **画图默认只发一张**：修复 AI 对话被模型记忆影响而连续发多张的问题。
  - `comfyui_draw` docstring 新增「数量规则」：默认只生成 1 张，除非用户明确要求多张，禁止连续重复调用。
  - 代码级单张保护：同一会话 4 秒内重复调用画图工具（`llm_draw`/`llm_img2img`）视为模型死循环，直接拦截并让模型收尾（第三方插件带 source 的主动调用不受影响）。

## v3.5.21

- **封面选图功能**：C 站抓取后不再自动定封面，而是下载最多 6 张候选图，弹出缩略图网格让用户**点选一张作为封面**（LoRA 与工作流封面均支持）；单张候选时自动采用。解决了 C 站 images 数组顺序与页面封面不一致导致抓错图的问题。

## v3.5.20

- **封面优先选 C 站主图**：C 站作者主封面的图片文件名以 `00001-` 开头（如 `00001-89982050.jpeg`）。选图时优先匹配该命名的条目（页面那张主图），否则回退第一张；候选图 URL/尺寸仍写日志便于比对。

## v3.5.19

- **封面抓取诊断**：抓取时记录候选图 URL 与尺寸到插件日志；响应新增 `cover_url` 字段，抓取成功 toast 显示"封面原址 URL"，便于比对 C 站页面那张封面到底是不是选中的那张（帮助定位图片选择偏差）。

## v3.5.18

- **封面落盘校验与路径透出**：封面图写入后校验文件是否存在且非空，失败时不再返回假成功（之前 `write_bytes` 异常被吞导致"文件夹没有图但配置显示有"）；写入成功/失败均写插件日志；响应新增 `save_dir` 字段，前端 toast 显示封面实际保存目录，便于排查路径。

## v3.5.17

- **封面选择与 C 站页面一致**：优先取版本内「第一张图」（即 C 站页面显示的封面/主图，作者排序第一），不再按竖图偏好选（可能选偏成示例图）。第一张下载失败时自动逐个 fallback 到后续图片。

## v3.5.16

- **C 站封面抓取加固**：多个候选图逐个尝试下载（单张 403/非图片不再导致整体失败）；封面图下载加 `Referer: https://civitai.com/` 头（CDN 可能要求），下载失败写日志。
- **新增 `civitai_api_key` 配置**：可选填 C 站 API Token，抓取请求带 `Authorization: Bearer`，规避 C 站对无 token 请求的限流/图片列表缺失（明明有预览图却拿不到的一种常见原因）。

## v3.5.15

- **删除确认弹窗居中**：`confirmDialog` 加 `margin:auto`，弹窗在屏幕水平垂直居中（此前默认左上角）。

## v3.5.14

- **修复 C 站封面抓到视频/无法打开**：封面选择只取 `type=image` 条目（排除视频）；下载后按 **magic bytes** 校验真实图片格式（JPEG/PNG/WebP/GIF），非图片内容直接丢弃，不再把视频存成 .jpg。扩展名按真实格式落盘。
- **抓取封面失败提示明确**：无有效图片预览时（该版本只有视频/无图），前端提示"未获取到有效封面"，不再静默。

## v3.5.13

- **C 站抓取封面/版本选择优化**：
  - 无 `modelVersionId` 时，不再盲信 API 数组顺序，改为按 `publishedAt` / `createdAt` / `updatedAt` 时间戳取**最新版本**（LoRA 与工作流封面都生效）。
  - 封面图选择：优先选 `images` 中**竖图**（宽≤高，符合 C 站封面习惯），否则取第一张。

## v3.5.12

- **工作流封面**：工作流新增封面图能力——卡片顶部显示 3:4 封面（点击看大图、无图显示占位）；「抓封面」按钮通过 C 站链接自动抓取封面图到本地（复用 lora_assets/ 目录）；「传封面」按钮上传本地图片；编辑弹窗新增 C 站链接与封面图字段。

## v3.5.11

- **工作流 / LoRA 卡片新增删除**：卡片操作区新增「删除」按钮（红色），点击弹二次确认后删除。
- **白名单改 textarea**：`allow_draw_users` 配置项改为多行文本框（每行一个 ID，兼容逗号），与提示一致。
- **工作流复制**：工作流卡片新增「复制」按钮，复制一份新工作流（名称置空）并打开编辑弹窗，填写名称并保存后创建；不填名称无法保存。

## v3.5.10

- **LoRA 抓取并入标题到别名**：C 站抓取后把模型标题加入别名（若不存在），方便 LLM 区分。
- **别名改 textarea**：编辑弹窗中别名字段改为多行文本框（每行一个别名），更易分辨；兼容旧逗号分隔数据。
- **列表别名只展示第一个**：LoRA 卡片别名只显示第一个（多余显示 +N 角标），详情弹窗展示全部别名。

## v3.5.9

- **修复 LoRA 封面大图关不掉**：关闭按钮原来定位在弹窗顶部外（-40px），可能被裁剪/不可点。改为悬浮在图片右上角内部（z-index 提升），并支持点击图片、点击遮罩关闭（ESC 由原生支持）。

## v3.5.8

- **LoRA 封面改进**：卡片封面改为 3:4 比例，点击封面弹出大图查看。
- **C 站链接新标签页打开**：链接点击在新标签页打开（`target="_blank" + rel="noopener noreferrer"`）。
- **LoRA 卡片精简**：列表不再直接展示触发词/描述，新增「详情」按钮弹窗查看（含名称/别名/底模/触发词/描述/C 站链接）。
- **C 站抓取版本识别修复**：支持链接中的 `?modelVersionId=` 查询参数（及 `/model-versions/数字` 路径），多版本 LoRA 会按链接指定版本精确匹配，不再默认取第一个版本导致底模抓错（如 ill / anima 版本混用）。

## v3.5.7

- **修复插件安装失败（KeyError: 'type'）**：上一版把配置分区元数据写进了 `_conf_schema.json`，AstrBot 加载插件时会把它当配置 schema 递归解析、报 `'type'` 错误导致安装失败。现已把分区映射移到前端硬编码，`_conf_schema.json` 保持纯配置 schema（所有节点均有 `type`）。

## v3.5.6

- **新增插件独立代理配置 `http_proxy`**：插件访问外部网络（C 站抓取等）可单独配置代理地址（如 `http://127.0.0.1:7890`），不再依赖 AstrBot 全局代理；优先使用本插件配置，其次 AstrBot 全局 `http_proxy`，最后环境变量兜底。
- **WebUI 配置界面分区 + 可折叠**：配置项按「服务器与模型 / 默认工作流 / AI 对话与 LLM / 出图行为 / 网络与代理 / 权限与图库」分组成卡片，可点击折叠/展开，页面不再一长条，便于区分与快速定位。

## v3.5.5

- **C 站抓取错误信息明确化**：C 站 API 请求失败不再显示空错误「抓取失败: 」，而是分类明确提示（10s 超时 / 连接失败 / 网络错误），并在插件日志记录详细信息；后端请求超时降到 10s，失败反馈更快。

## v3.5.4

- **工作流弹窗的 Anima 改为开关样式**：Anima 工作流从复选框改为开关（toggle），带说明文字，更直观。

## v3.5.3

- **C 站抓取超时优化**：前端抓取请求超时从 6s 放宽到 60s（原 6s 不足以等 C 站响应）；后端封面图下载独立 15s 超时，避免总耗时超限。若仍报「路由不存在(404)」，说明插件 Python 代码未重载——请重启/重载 AstrBot 插件（`lora/fetch` 路由需 v3.5.0+ 并重载后注册）。

## v3.5.2

- **日志搜索修复**：搜索改为后端全量搜索并重新分页（不再只搜当前页）；支持按 QQ 号（user_id）、用户、消息、提示词模糊匹配。
- **LoRA / 工作流弹窗编辑**：添加/编辑改为弹窗形式（不再跳转配置页），弹窗内可编辑名称、底模、别名、触发词、描述、C 站链接、封面图（LoRA）；名称、底模、别名、服务器、文件、Anima、默认 LoRA（工作流）。
- **抓取按钮提示**：未配置 C 站链接时点击「抓取」会提示先填链接，不再无响应。
- **添加按钮美化**：LoRA / 工作流新增按钮改为主题色样式。

## v3.5.1

- **WebUI 新增「工作流」卡片视图**：与 LoRA 视图类似，卡片展示工作流名称、别名、底模、服务器、Anima 标记、文件与可用 LoRA 列表（按底模匹配），支持跳转配置页编辑。
- **日志「出图记录」表格优化**：表格高度加高（560→640px），分页器从表格滚动容器内移出，固定在表格下方，翻页更顺手。

## v3.5.0

- **LoRA 增加底模（base_model）分类**：LoRA 库与工作流均可选 anima / z-image-turbo / krea2 / illustrious（留空=通用）。工作流与 LoRA 底模匹配校验，`/loralist` 展示底模与不匹配标注。
- **LoRA 配置扩展**：新增触发词（多行）、描述、C 站链接、封面图字段；`keywords` 语义改为「别名」，与工作流别名统一；`loras_text` 支持 `名称|权重|启用|底模` 四字段（兼容旧格式）。
- **C 站抓取**：WebUI 填 C 站链接点「抓取」按钮，自动下载封面图到本地 `lora_assets/` 并填入触发词/描述/底模；代理自动使用 AstrBot 的 http_proxy。
- **comfyui_loras LLM 工具**：AI 对话可查询 LoRA 库（按底模过滤），携带别名/描述/触发词，绘图工具 docstring 要求先查再引用。
- **WebUI LoRA 卡片视图**：新增「LoRA」页，卡片式展示封面图（无图默认占位图）、别名、底模、触发词、描述，支持编辑/上传封面/抓取。
- 新增接口：`POST /lora/fetch`、`POST /lora/upload_image`、`GET /lora/image`。

## v3.4.6

- **统计排行健壮性修复与优化**：同 user_id 改名后排行显示确定的名字（`MAX(user_name)`）；排行输出补 `last_ts` 字段（合并行与普通行一致）；新增 `created_at` 索引，加速近 24 小时趋势查询（图库量大时更明显）。

## v3.4.5

- **WebUI 统计「查看更多」弹窗优化**：弹窗列表中每个 QQ 号现在同时显示对应的生图数量；弹窗改为在整个浏览器窗口居中显示。

## v3.4.4

- **WebUI 统计「合并插件记录」的 QQ 列优化**：合并后 QQ 号很多时，最多只展示前 3 个，并提供「查看更多」按钮，点击弹出弹窗查看该用户的完整 QQ 号列表。
- **近一天生图数量图数字配色调整**：图上数量数字改用青色（不再与紫色面积图同色），视觉效果更清晰。

## v3.4.3

- **WebUI 生图统计新增「合并插件记录」开关**：开启后把 user_name 为 PrivateCompanion 等插件来源的分散记录合并为一条（user_id 逗号拼接、数量求和、重新排名）；关闭恢复默认按用户 ID 分组统计。
- **近一天生图数量趋势图优化**：改为 24 小时滚动窗口（从昨天当前整点到今天当前整点）；X 轴只显示「小时:00」（不再带日期）；每个数据点带悬浮提示（小时 - 数量 张），非 0 时段直接在图上显示数量。

## v3.4.2

- **WebUI 生图统计排行新增「QQ」列**：排行榜展示用户（user_name）与 QQ（user_id）两列，便于区分同一名称下的不同用户 ID，也能看清其他插件（如 PrivateCompanion）发图记录对应的真实 ID。

## v3.4.1

- **新增发图白名单 `allow_draw_users`**：可配置允许绘图/发图的用户 ID 列表（逗号或换行分隔）。留空则所有用户都能发图（默认）；非空时，仅名单内用户可触发指令绘图 / AI 对话发图，其余用户会收到无权提示且不会真正生图。

## v3.4.0

- **WebUI 新增「统计」页**：按用户统计生图数量排行（支持今天 / 近 3 天 / 近 7 天 / 全部 四个范围），以及近一天的生图数量面积图（按小时分桶）。新增后端接口 `GET /stats/ranking`（用户生图排行）与 `GET /stats/trend`（小时趋势），每个面板带「刷新」按钮。

## v3.3.9

- **AI 对话尊重用户取消/拒绝画图**：完善 `comfyui_draw` 与 `comfyui_img2img` 两个 LLM 工具的触发提示，新增「用户明确表示不要发图/取消/停止/不需要画图时，绝不调用画图工具、仅用文字回应」的规则，避免用户明确拒绝后仍被误触发调用画图工具（从而在服务器离线时反复报「连接不上绘图服务器」）。

## v3.3.8

- **出图完成的文件信息小报告改为配置开关**：新增 `show_draw_report`（bool，默认 false）。关闭时，出图后不再输出包含尺寸/大小/耗时/时间的小报告；开启后恢复输出。

## v3.3.7

- **调整 `convert_webp_to_png` 配置项位置**：从默认工作流配置中间移到「出图行为」分组（`return_queue_position` 旁），避免与工作流配置混排。

## v3.3.6

- **webp 转 png 发送副本改为配置开关**：新增 `convert_webp_to_png`（bool，默认 false）。开启时，出图发送前用 Pillow 把 webp 转成 png 临时副本再发送（归档仍保留原 webp）；默认关闭，直接用原图发送。

## v3.3.5

- **回退 v3.3.2 / v3.3.3 的「AI 对话画图 LLM 收尾 + photo_tool_sent 抑制尾随」方案**（实测效果不理想）。代码回退到 v3.3.1 行为：`comfyui_draw`/`comfyui_img2img` 发图时仍做 **webp→png 发送副本**，保留原有队列提示、小报告（`_DRAW_DONE_HINTS`）与 `event.send` 发图逻辑；移除 `_llm_generate_closing`、`notify_done` 参数、`_private_companion_photo_tool_sent` 标志设置。若 AI 对话画图仍出现文本重复，根因在伴侣插件 6.0.10 的 `suppress_empty_photo_tool_followup` 只覆盖自家 photo 工具，需从伴侣插件侧解决。

## v3.3.1

- **修复生成的 webp 图片推送失败、只剩 `<pc_history_media images="1" />` 占位符**：ComfyUI 输出常为 webp，而部分适配器（onebot/QQ 等）在 Agent 工具场景下对 webp 内联推送失败，AstrBot 会把该图片转成历史媒体占位、导致图片没发出来（图库仍正常归档）。现改为：`_do_draw` 出图后，若文件为 webp 且环境有 Pillow，发送前先用 Pillow 转一个 **png 临时副本**用于 `event.send` / 伴侣发图；**归档仍保留原 webp**（内容寻址不变），图生图兜底缓存也用原 webp。

## v3.3.0

- **修复 WebUI 底部出现空白悬浮小块**：底部提示 toast 在未显示时仅靠 `translateY(160%)` 移出屏幕，空容器仍会露出一小块。现改为默认 `opacity:0; visibility:hidden`，`.show` 时显示，不显示时彻底不可见。

## v3.2.10

- **图生图大图并排布局调整**：参考图（源图）移到**左侧**，结果图移到**右侧**；「参考图 / 结果图」标注文字移到**图片下方**（此前在图片上方）。

## v3.2.9

- **图库大图信息面板：仅提示词区域独立滚动，其余信息固定**：信息面板改为 flex 纵向布局且不再整体滚动（`overflow:hidden`），其余信息项（SHA/类型/工作流/尺寸/大小/耗时/出图时间等）固定显示；「提示词」单独一项占满剩余高度、在该区域内独立滚动（`.info-prompt`）。小屏（≤680px）下仍允许信息面板整体滚动以便查看。
- **信息栏加宽**：右侧信息面板宽度由 340px → 380px。

## v3.2.8

- **图库大图改为全屏 + 半透明蒙层展示**：大图弹窗由「小弹窗」改为占满屏幕（100vw×100vh），背景加深半透明蒙层（带轻微模糊）。右侧信息面板固定宽度（340px，`flex:0 0 340px`），图生图并排展示时不再被图片区挤压，始终可见。
- **修复图库「图生图」类型筛选筛不出来**：图生图成品图的 `source` 仍是 `gen`（`is_img2img=1`），而后端 `search` 用 `source=?` 过滤，前端下拉传的 `type=img2img` 匹配不到任何记录。已改为 `type=img2img` 时按 `is_img2img=1` 过滤，其余 `gen/ref/user` 仍按 `source` 过滤。
- **图库类型筛选下拉框美化**：改为自定义下拉外观（去原生箭头、加渐变三角、更舒适的内边距与聚焦高亮），与整体风格一致。

## v3.2.7

- **修正工作流别名 `aliases` 字段类型**：v3.2.6 将 `aliases` 设为 `type: "string"` + `multiline`，但 WebUI 渲染 textarea 实际是依赖 `type: "text"`（与 LoRA 的「提示词预设」一致），导致该字段在界面上仍是单行、无法换行输入。已改为 `type: "text"`，现可在 WebUI 与原生后台正确显示为多行 textarea，支持逗号或换行填写多个别名。

## v3.2.6

- **「工作流别名」改为每个工作流条目内的字段**：在工作流列表每个条目的「工作流名称」表单项下方新增「工作流别名」（`aliases`，textarea 多行）——把外部调用方（如伴侣插件）传入的、会命中本工作流的其它名字填进来，多个用逗号或换行隔开，如 `anime_selfie_workflow`、`ComfyUI default`。`_resolve_workflow` 匹配前会先遍历各工作流的别名（大小写不敏感、忽略首尾空白），命中即映射到该工作流的真实名称；未命中仍按原逻辑回退默认工作流。WebUI 渲染为多行 textarea，支持换行输入。（替代此前 v3.2.5 的全局 `workflow_aliases` 配置项，已移除该全局项。）

## v3.2.4

- **修复画图开始提示与队列提示重复**：v3.2.0 引入了「提交前即时反馈（稍等，马上来）」+「提交后队列位置提示（前面排着 N 个）」，两条会同时出现、显得重复。现**去掉提交前即时反馈**，统一在提交返回后只发一条 `_queue_hint`：无队列（ahead<=0）→「稍等，马上来」；有队列（ahead>0）→「前面排着 N 个」。伴侣 proactive（`notify_pending=False`）不发。

## v3.2.3

- **修复「找不到工作流」报错：绘图入口容错回退默认工作流**：`_do_draw`（绘图真正入口，可能收到伴侣/LLM 传入的无效工作流名，如 `ComfyUI default`）改为 `fallback_on_missing=True`——当传入的工作流名在当前列表里找不到时，不再报错中断（不再提示「绘图配置有误：找不到名为…」），而是容错回退到按「风格优先级 + 文生图/图生图」配置的默认工作流：
  - 未传图（文生图）→ 按 `default_style_priority`（默认 anime）找对应**文生图**默认工作流（动漫文生图 / 真人文生图）
  - 传了图（图生图）→ 按优先级找对应**图生图**默认工作流（动漫图生图 / 真人图生图）
  - 默认工作流也未配置 → 回退第一个工作流
- 同时保留校验能力：`/draw --wf`、`/workflows set` 等显式指定工作流的指令仍走 `fallback_on_missing=False`，用户指定不存在的工作流名仍会提示可用列表（校验行为不变）。新增 `_pick_default_workflow_name()` 统一「按风格优先级 + 文生图/图生图选默认工作流」逻辑，供 `_resolve_workflow` 复用。

## v3.2.2

- **修复伴侣插件文生图被误判为图生图而中断**：v3.1.8 把「指定了 `img2img_workflow`」也当作图生图意图，但伴侣插件主动生图（proactive）即使是文生图也会顺带带上默认的 `img2img_workflow` 参数。结果伴侣文生图被误判为「图生图但无参考图」，在 `img2img_fallback=prompt` 下直接返回「图生图需要一张参考图」提示，伴侣以为失败就回退到在线图片 API。现区分「强 / 弱」图生图信号：
  - **强信号**：显式传了 `image` 参数（无论解析成败）或本次消息/引用里真有图 —— 确为图生图，无参考图时走 `img2img_fallback`（prompt 提示 or txt2img 回退）。
  - **弱信号**：只指定了 `img2img_workflow`、但既没传 `image`、消息里也没图 —— 常见于伴侣文生图顺带带上默认工作流，此时直接回退对应风格文生图（真人图生图→真人文生图，动漫图生图→动漫文生图），不再中断，避免误伤伴侣文生图。

## v3.2.1

- **修复 AI 对话（comfyui_draw / comfyui_img2img）画图后模型复述文件信息**：工具成功生图后返回给模型的文本原为「图片已发送给用户（含文件详情）…」，其中「含文件详情」措辞会诱导模型把图片的文件名/尺寸/大小/耗时/格式等元数据复述给用户。已改为不含任何文件信息提示的文本：明确指示「不要描述图片的文件名、尺寸、大小、耗时、格式或任何技术细节」，只做简短自然收尾。

## v3.2.0

- **画图指令/AI对话提交后立刻返回「正在处理」即时反馈**：此前排队提示要在 `POST /prompt` 返回后才发送；当后端是中转站（其 `/prompt` 可能同步阻塞到前面任务推进才返回）或直连 ComfyUI 排队时，用户会一直等到上一幅图画完才收到反馈。现改为：`_do_draw` 在提交 `queue_prompt` **之前**先 `_send` 一条「正在处理/稍等」即时提示（受 `return_queue_position` 控制），确保立刻得到响应；提交返回后再按 `X-Queue-Position`/本地队列补发精确的「前面还有 N 位」提示（仅 `ahead>0` 时补发，避免无排队时与即时提示重复）。伴侣插件 proactive（机器人主动生图）通过 `notify_pending=False` 跳过该即时提示，避免打扰。

## v3.1.10

- **修复 WebUI 底部 toast 提示被屏幕遮住一部分**：`bottom:32px` 抬高到 `56px`、`z-index` 提到 `99999`，并加 `max-width`/自动换行，避免长文本溢出或贴边被遮挡。
- **修复大图弹窗图片被截断、展示不全**：此前 `.image-dialog-imgwrap` 用 `flex:1 1 0`（basis 0）配合 `align-items:stretch`，会被强制拉伸/压缩，加上 `overflow:hidden` 导致长图/高图被截断。现改为图片按 `max-height` 完整自适应显示（`flex:0 1 auto` + `align-items:flex-start`），弹窗体 `overflow:auto` 兜底，图生图并排两张图也各自 `object-fit:contain` 完整展示。

## v3.1.9

- **排队位置优先读取中转站响应头 `X-Queue-Position`，直连 ComfyUI 时回退本地队列**：`ComfyUIClient.queue_prompt` 现解析中转站成功响应头 `X-Queue-Position`（语义＝「入队那一刻前方还有几个任务，含正在运行的」）并随返回体带回；`_do_draw` 提交后优先用它作为排队提示与动态超时估算的 `ahead`，日志区分「来自中转站响应头 / 回退本地队列」。由于后端地址不一定是中转站（可能是直连 ComfyUI），未带该响应头时自动回退到原有的本地队列统计，两端逻辑互不影响。

## v3.1.8

- **修复「只指定 img2img_workflow 却没传参考图」被静默当作文生图**：`comfyui_draw` 的图生图意图判定此前只看 `image` 参数；当 LLM/调用方只传了 `img2img_workflow`（如用户说「再来一次图生图」但没带图）而没传 `image`、消息里也无图时，会被误判为 `is_img2img=False`，导致 `img2img_workflow` 被忽略、直接跑默认文生图工作流。现改为：指定了 `img2img_workflow` 同样视为「图生图意图」，取不到参考图时进入 `img2img_fallback` 处理（默认 `prompt` 提示重发图；设 `txt2img` 则按风格回退对应文生图），不再静默乱画。

## v3.1.7

- **大图弹窗：图生图的「结果图 + 参考图」改为横向并排，同一屏可见**：此前两张图受宽度限制会换行变成上下排列，用户要求能在一屏里同时看到两张图。现改为强制横向并排（`image-dialog-imgs` 设 `flex-wrap:nowrap`，图生图时两张图各占 50%、各自 `object-fit:contain` 保持比例），右侧信息面板保持不变。

## v3.1.6

- **新增「图生图取不到参考图时的处理方式」配置项 `img2img_fallback`**：可选 `prompt`（默认，提示用户重发图，不降级）/ `txt2img`（回退为文生图）。修复根因：当调用方/伴侣插件传入的 `image` 路径在本机不可达时，`got_explicit_image` 为 False 且事件里也无图，导致 `is_img2img` 被误判为 False、静默当作文生图去跑默认工作流瞎画。现改为只要调用方显式传了 `image` 参数即视为「图生图意图」；取不到参考图时按配置决定：`prompt` 直接提示、`txt2img` 按原风格回退（真人图生图→真人文生图，动漫图生图→动漫文生图），绝不混用默认文生图工作流。
- **WebUI 出图记录新增「工作流」列**：表格列头增加「工作流」，展示每条记录使用的工作流名（取 `recent_records` 返回的 `workflow` 字段，超长省略显示）。
- **WebUI 大图弹窗美化与标签修正**：① 清理重复/冲突的 `.image-dialog` 样式定义，统一弹窗布局（结果图 + 参考图并排，参考图更窄），修复 form 布局被 `align-items:center` 覆盖导致的错位；② 文生图不再顶部显示「结果」标签，只有确实绑定参考图的图生图才并排展示「结果图 / 参考图」两个标签；③ 参考图缺失（旧图生图记录未绑定 ref_sha256）时保持干净的单图展示，不再留一块空白。
- **WebUI 配置渲染支持 options 下拉**：`renderField` 对带 `options` 字符串数组的 string 配置渲染为下拉框，覆盖 `default_style_priority`（anime/real）与新配置 `img2img_fallback`（prompt/txt2img）。

## v3.1.5

- **WebUI 出图记录：图生图可查看并关联源参考图**：① 出图记录「预览」列，图生图记录增加「图生图」标记，并在结果缩略图旁附加一张「参考图」小缩略图（点击并排查看结果 + 参考图）；② 大图弹窗改造为可并排展示「结果」与「参考图（图生图源图）」两张图并各自标注，图生图记录点击任一张图均进入并排视图；依赖图库 `images.ref_sha256` 字段（后端 `gallery/image?meta=1` 已返回）。
- **WebUI 配置项：默认工作流改为下拉选择**：`default_workflow` / `default_workflow_real` / `default_img2img_workflow` / `default_img2img_workflow_real` 四个默认工作流配置项，在 WebUI 配置页渲染为「从已配置工作流名」动态下拉，避免手敲工作流名出错；`default_style_priority`（anime/real）本就为下拉。

## v3.1.4

- **修复 `default_style_priority` 配置项在 WebUI 显示 `[object Object]`**：`options` 误用 `{value,label}` 对象数组，AstrBot 前端只支持字符串数组，已改为 `["anime", "real"]`。

## v3.1.3

- **新增「风格优先级」配置项 `default_style_priority`，决定默认工作流动漫/真人谁优先**：可选 `anime`（动漫优先，默认）/ `real`（真人优先）。此前默认工作流顺序被写死为动漫优先，现改为由该配置控制——`real` 时未指定工作流会优先取真人默认、空了再回退动漫；并补一条日志打印最终选定的默认工作流名与优先级。4 个具体工作流名配置（`default_workflow` / `default_workflow_real` / `default_img2img_workflow` / `default_img2img_workflow_real`）保持不变。

## v3.1.2

- **新增两个真人默认工作流配置项，形成 2×2 默认矩阵**：`default_workflow`（默认动漫文生图）、`default_workflow_real`（默认真人文生图）、`default_img2img_workflow`（默认动漫图生图）、`default_img2img_workflow_real`（默认真人图生图）。`_resolve_workflow` 在未指定工作流时按「动漫优先、真人兜底」选择（文生图：动漫文生图→真人文生图→第一个；图生图：动漫图生图→真人图生图→动漫文生图→第一个）。
- **`/workflows` 指令可设置全部 4 个默认**：`set`（动漫文生图）、`set_real`（真人文生图）、`set_img2img`（动漫图生图）、`set_img2img_real`（真人图生图）；列表与 `comfyui_workflows` 工具回复均展示 4 个默认工作流当前值。

## v3.1.1

- **补充关键决策日志（便于定位"跑错工作流/过滤没生效"）**：① `_do_draw` 解析工作流后打印 `请求名 / is_img2img / 实际选用工作流名 / server`，一眼看清是否回退到默认工作流；② `llm_draw` 工作流决策处打印 `is_img2img / 指定 img2img_workflow / 指定 workflow / 最终选用工作流`；③ `llm_draw` 过滤分支打印 `过滤开关 / 来源 / 是否伴侣插件`，确认过滤是否真的生效。
- **版本号升到 v3.1.1**：前次 v3.1.0 因打包撞版检测（dist 已存在同版本 zip 会拒绝覆盖）导致后几次代码改动未进包；本轮升级小版本号以强制重新打包，确保日志增强等改动真正落地。

## v3.1.0

- **提示词过滤改为配置总开关（默认关闭，不过滤）**：保留 `filter_companion_prompt` 配置项（默认 `false`）。关闭时——无论原生调用（`/draw`、AI 对话、Agent）还是伴侣插件调用——都**完全不做任何提示词改写，原始提示词原样透传** ComfyUI（连通用拆分/清洗都不做）。开启时，伴侣插件（`source` 命中标记）走完整过滤（通用拆分清洗 + 专属过滤：`_format_companion_prompt` 抽取用户诉求与构图连续性，过滤时间/日程/位置/情绪等无关事实与 Avoid/Do not 负面约束）；原生调用同样归属此过滤功能，由本开关统一控制。
- **图生图取不到参考图不再降级为默认文生图工作流**：`llm_draw` 中原本"判定为图生图但参考图没取到就静默降级成文生图、用默认工作流瞎画一张无关图"的行为已移除。现在一旦判定为图生图却取不到参考图（用户发图/引用解析失败、LLM image 参数下载失败等），直接返回提示「请先发送一张参考图……」交给调用方回传用户，不再偷偷走默认工作流。`/img2img` 指令与 `comfyui_img2img` 工具本就如此，行为已统一。
- **增强取图诊断日志（解决"图生图老跑到默认工作流"难定位）**：① `image` 参数解析失败日志现在明确指出"该路径在本机不存在（调用方/伴侣插件传来的可能是另一容器或已清理的 temp 路径），若本应走图生图请传入当前服务器真实可用的图片路径或 URL"；② 图生图无图/终止日志现在打印用户期望的工作流名（如 `期望工作流=真人图生图`），并明确"不会降级为文生图/默认工作流"；③ 文生图模式日志改为"无图生图意图"，与图生图意图区分，避免误导。

## v3.0.19

- **`filter_companion_prompt` 改为提示词处理总开关**：之前该开关只控制「专属过滤」，而通用拆分/清洗（清方括号标题、删 Negative 段、切 Avoid 软信号）始终生效，导致关闭后日志仍出现「过滤」字样且提示词仍被改写。现改为：关闭时**完全不做任何提示词改写，原始提示词原样透传** ComfyUI；开启时才做通用拆分 + 专属过滤。对应 `_conf_schema.json` 的 hint 同步更新。
- **拆 prompt 调试日志降级为 DEBUG**：`_split_external_prompt` 内的 `[拆prompt][DBG]` 日志原先无条件用 `logger.info` 打印（含「过滤后正向提示词」字样），会污染 INFO 日志。改为 `logger.debug`，仅写入 webui.log（DEBUG 级），控制台不再出现。

## v3.0.18

- **图库单张收藏/取消收藏补回执**：之前 `/图库 收藏 10`（单张）收藏成功后没有任何回复，用户误以为"指令没生效"。改为单张收藏成功回复「已收藏 ★（10）」、取消收藏回复「已取消收藏（10）。」；多张仍走「已收藏 N 张，跳过 M 张 ★」汇总。

## v3.0.17

- **图库每页显示数量做成配置项**：`gallery.page_size`（整数，默认 5，有效范围夹紧到 1~50）控制列表/收藏列表每页条目数；原硬编码的 `page_size = 5` 改为读取该配置。`_conf_schema.json` 新增对应配置项（图库面板可调）。

## v3.0.16

- **图库列表去掉「工作流:」「时间:」「标签:」字样**：展示只保留值本身，用 `|` 分隔，不再显示冗余字段名。普通/收藏列表形如 `序号 描述 | default | 08-06 03:13 | 👤 用户名`；搜索列表额外以 ` | #标签1 #标签2` 接在描述后。

## v3.0.15

- **图库列表格式改回单行 + `|` 分隔**：上一版把工作流/时间/标签拆成「中文标题 + 换行」两行，用户反馈其实只想要主行后面用 `|` 串起来、不要额外加「工作流:」标题和换行。故三处列表（普通列表、收藏列表、搜索结果）统一改回 `序号 描述 | 工作流: xxx | 时间: xxx`（搜索额外 ` | 标签: ...`，管理员视图 ` | 👤 用户名`）的单行 `|` 分隔样式。同时补上搜索循环里漏定义的 `_uid`/`_uname` 变量，避免管理员视图渲染时 NameError。

## v3.0.14

- **图库 render 模式改回 AstrBot 参考渲染为主路径**：之前自写的 Pillow 渲染被反馈「字粗糙、不如别人用 AstrBot 渲染的漂亮」。复盘确认此前「字模糊」的真正根因是 `Image(url=)` 报错导致 AstrBot 渲染从未成功（直接回退文字），并非模板质量问题。故将 `_send_display` 的 render 分支优先级反转：**优先用 AstrBot 自带 `text_to_image`（参考 HTML 模板，美观清晰）**，仅当该服务不可用/返回空/发送异常时，才用内置 Pillow 渲染做兜底，再失败才回退文字（带 ⚠ 提示）。`display_mode` 配置项仍为下拉框 `text`/`render`，无需改动。

## v3.0.13

- **图库管理员/全部视图不再展示 `sid:` 技术字段**：列表、收藏列表、搜索结果的管理员视图（及全部列表）原先显示 `| sid:xxxx` 这类内部会话标识，对管理员无意义且不友好。改为显示用户图标 + 名称：`| 👤 用户名`（无名称时回退 user_id，再无则「匿名」）。管理员仍能直观区分是谁的图，且不再暴露内部 sid。

## v3.0.12

- **图库列表字段区分 + 修复 Pillow 渲染换行错乱**：
  - 列表/收藏列表/搜索结果的展示格式改进：工作流、时间、标签都加上中文标签并分行显示（如 `工作流: default   时间: 08-06 03:13`、`标签: #合照 #猫`），不再把「工作流 | 时间」裸挤在一行，字段一目了然。
  - 修复 Pillow 渲染图片的换行错乱：`_render_gallery_text_pillow` 原按 `font.getlength(ch)` 折行，但 emoji（❤️）等字符 getlength 返回 0/异常值，导致整行折行计算错乱。新增 `_ch_w` 估算：emoji/异常字符用保守近似宽度（约一个字宽），空白约 0.3 字宽；并对超长无空格串（URL/sha 等）强制硬断，避免溢出画布。

## v3.0.11

- **图库 render 模式改用内置 Pillow 高清渲染（解决字模糊）**：之前 `/图库` 的 render 展示依赖 AstrBot 的 `text_to_image`（HTML 模板渲染），其 `render_t2i` 不接受字号/宽度/缩放参数，模板默认字小且生成图易被压缩，导致渲染出的字发虚模糊。
  - 新增 `_render_gallery_text_pillow`：用 Pillow 把展示文字绘制成图片，**2x 超采样抗锯齿**（大画布大字绘制后缩回目标尺寸）+ 22px 字号 + 1.6 行距 + 白底深灰字；按字符宽度自动折行兼容中英文混排；自动探测系统中文字体（Windows 雅黑/黑体、Linux 文泉驿/Noto CJK、macOS 苹方），输出 PNG 到 `data_dir/gallery_render/`。
  - `_send_display` 的 render 分支改为优先用该内置渲染；Pillow 不可用/失败 → 回退 AstrBot `text_to_image` → 再失败 → 回退文字（带 ⚠ 提示）。

## v3.0.10

- **图库提示文案去掉 sha 相关说明**：列表/搜索/收藏列表/统计等展示里的「发图用：/图库 取图 <序号>」提示，以及「取图/收藏/取消收藏/打标签/公开/私有」的用法提示，统一移除「也支持 sha 前几位」「<编号或sha前几位>」等面向用户的 sha 说明，改为只提示用序号（上方「N.」左侧的数字）。（注：用 sha 前几位定位图片的能力本身仍保留，仅提示文案不再提及，避免对普通用户造成困惑。）

## v3.0.9

- **修复：图库 render 模式发送图片报 `Image.__init__() missing 1 required positional argument: 'file'`**：`_send_display` 误用 `Image(url=url)` 构造图片组件，而 AstrBot 的 `Image.__init__` 第一个必填参数是 `file`（不是 `url`）。`text_to_image` 返回的是**本地文件路径**，故改用 `Image.fromFileSystem(path)`（http(s) 才走 `Image.fromURL`）。修复后 render 模式可正常把列表/搜索/统计渲染成图片发送。

## v3.0.8

- **修复：伴侣专属过滤把中文描图整体丢弃**：`_format_companion_prompt` 的白名单策略只保留带英文标题（如 `user request`、`[Composition and continuity]`）的段，而用户的**中文描图**常落在非白名单段（裸中文段落、`[Scene, style and final preset]` 等），会被整体过滤掉，表现为「中文提示词被过滤」。
  - 新增「中文保护」兜底：白名单段之外、所有**含中文字符且非方括号标题行**的内容行也一并保留（中文是用户出图意图核心，绝不丢；纯英文事实段仍按白名单丢弃）。已保留的 chunk 内容做去重，避免重复。
  - 注意：Anima 工作流（is_anima=true）下，含中文的 prompt 仍会走 Danbooru 翻译成英文标签（这是二次元模型出图刚需）。翻译成功时整段中文被替换为英文标签属预期行为；若希望中文也保留，可在配置 `danbooru.append_original=true` 改为「中文 + 英文标签」并存。翻译失败时自动回退保留原始中文。

## v3.0.7

- **图库 `/gallery` 支持多张批量操作**：「取图 / 收藏 / 取消收藏」现支持一次传多个目标，序号或 sha 前缀用逗号或空格隔开（如 `/图库 取图 1,2,3`、`/图库 收藏 1 2 5`）；LLM 工具 `comfyui_gallery` 的 send 模式也支持 `keyword="1,2,3"` 一次发多张。新增 `_parse_gallery_targets` 统一按 `, ，` 与空白切分；多张时汇总「已发 N / 失败 M」「已收藏 N / 跳过 M」。
- **修复：收藏列表跨会话不显示（「收藏两张只显示一张」）**：收藏列表此前带 `session` 过滤，`cross_session=false` 时只显示当前会话收藏的图，其他会话收藏的被隐藏。改为用户级（跨会话）可见。同时把 `ImageStore.star` 的更新从 `WHERE sha256 LIKE 前缀%` 改为**完整 sha256 精确匹配**，消除短前缀误中多张导致收藏计数异常的隐患。
- **列表已收藏标记更醒目**：普通列表 / 收藏列表 / 搜索结果中，已收藏的图改用红色爱心 `❤️` 标记（未收藏不占位），替代原来的灰色 `★`。
- **图库展示方式改为下拉框 + 渲染失败可见提示**：`_conf_schema.json` 的 `gallery.display_mode` 加 `options: ["text","render"]`（面板渲染为下拉框）；`render` 模式下若渲染服务返回空或抛异常，回退文字时附 `⚠` 提示，便于定位 AstrBot「文本转图片」是否启用且已选激活模板。
- **伴侣插件专属过滤修复（v3.0.6 已合入本版基线）**：`_format_companion_prompt` 改为白名单段保留，放行 `additional outfit preference` / `additional visual recognition notes` / `visual continuity reference` 等承载出图标签的节，配置框里的词不再被丢弃。

## v3.0.6

- **修复伴侣插件专属过滤 `_format_companion_prompt` 丢弃穿搭/外观配置词**：此前过滤逻辑只保留 `user request:` 首行与 `[Composition and continuity]` 区块，把 `additional outfit preference:`（伴侣插件的 `daily_outfit_photo_prompt` 就落在这里）、`additional visual recognition notes:`（狐娘等角色人设）、`visual continuity reference:` 等承载出图标签的节整体丢弃，导致用户在伴侣插件配置框填的「teenager, 18-19 years old, cute」等词完全不生效。
  - 改为「白名单段保留」策略：用统一正则按标题把正向段切成 `(标题, 内容)` 块，只保留白名单内的节（`user request` / `additional visual recognition notes` / `additional outfit preference` / `visual continuity reference` / `composition and continuity`），丢弃纯事实/元指令节；首个白名单块之前的零散首行仍当作 user request 补回。负向段处理不变（保留标签、去掉 `Do not ...` 元指令与占位符）。
  - 注意：即使放行，真人/写实工作流画二次元兽耳娘（狐娘等）仍勉强，建议在 `daily_outfit_photo_prompt` 等配置里补性别锚（如 `1girl` / `female`）以稳定出女性角色。

## v3.0.5

- **调试日志改为完整展示原始提示词与过滤结果**：`[拆prompt][DBG]` 现在会把 `_split_external_prompt` 收到的**原始输入**和**过滤后的正向提示词**完整打印（超长内容按 400 字符分段，避免单行被截断），便于人工直接对比"过滤前/过滤后"到底差在哪。仅用于排查提示词切分问题，确认无误后可移除。

## v3.0.4

- **最终兜底清理正向内的负面词表**：在 `llm_draw` 中，无论走通用拆分还是「陪伴插件专属过滤」，最后都会对正向提示词再执行一次 `_strip_inline_negative`——把 `Avoid` / `Do not` / `Respect ... exclusions` 软信号之后的残留负面（含尾部大段逗号负向词表）强制清除，杜绝"专属过滤覆盖回原文导致负面残留"的漏网。
- **新增调试日志** `[拆prompt][DBG]`：在 `_split_external_prompt` 中打印输入长度、是否含 `Negative prompt:` 标记、是否含 Avoid 软信号、走了哪个分支及返回结果。用于排查"提示词未被切分"类问题（确认该函数是否真的被调用、收到什么内容）。
- 说明：若上一条 v3.0.3 修复后仍复现，本版本通过"最终兜底 + 调试日志"双保险定位并兜底。

## v3.0.3

- **修复：专属过滤不再依赖 `source` 字段**。此前「陪伴插件提示词专属过滤」(`filter_companion_prompt`) 要求 `source` 命中「我会永远陪着你」才生效，但伴侣插件很难把 source 透传过来，导致开启开关也没用。现改为**仅由开关控制**——只要开启就对 `comfyui_draw` 传入的提示词做过滤。
- **增强通用兜底 `_split_external_prompt`**：无论是否含 `Negative prompt:` 标记，都会再次用 `Avoid` / `Do not` / `Respect ... exclusions` 软信号切分，把残留在正向段内的负面词表（如尾部大段逗号负向词表）清理掉，正向只保留构图描述与约束。

## v3.0.2

- **外部提示词统一「只取正向」**：`_split_external_prompt` 增强为对**所有来源**生效（不带 source 也处理）——正向与构图约束全部保留，负面直接删除（不输出到负向节点，回退调用方自带的 negative_prompt）。新增 `_clean_prompt_markers` 统一清理方括号分节标题（`[User image request]`、`[Scene, style and final preset]`）、`[section compacted]` 占位符与控制字符，**保留中文描图**；无 `Negative prompt:` 标记时，用 `Avoid` / `Do not` / `Respect ... exclusions` 软信号切分，软信号之后视为负面直接删除，无标记的自然语言描述原样返回。
- **新增配置开关「陪伴插件提示词专属过滤」**（`filter_companion_prompt`，默认关闭）：开启后，当「我会永远陪着你」等伴侣插件带 source 标记调用时，额外启用 `_format_companion_prompt` 抽取用户诉求与构图连续性段落、过滤与出图无关的事实/元指令；关闭时（默认）仅做上述通用处理，不误伤常规 /draw 与 AI 对话调用。

## v3.0.1

- **图生图优先选「名字带图生图」的工作流**：`comfyui_draw` / `comfyui_img2img` 的工具描述（docstring）新增"优先选择名称含「图生图」字样的工作流"的规则，LLM 选图生图工作流时优先匹配专为图生图设计的工作流。
- **图生图失败提示收敛**：找不到图加载节点（LoadImage）时，不再把"工作流没有 LoadImage 节点 / 请在 image_node 手动填键名"等内部配置细节发给用户，改为日志记录详细原因、给用户回复简洁的"没找到对应的画图流程"。
- **技能与文档同步**：`skills/comfyui-draw/SKILL.md` 新增"铁律 2.5 图生图优先选名字带图生图的工作流"，README 的图生图说明补充"图生图工作流最好命名为带「图生图」字样"的建议。

## v3.0.0

- **图库展示支持图片渲染**：新增 `gallery.display_mode` 配置（`text`=纯文字 / `render`=图片渲染），控制 `/图库` 的列表 / 搜索 / 找标签 / 收藏列表 / 统计等展示内容如何发送。
  - `render` 模式：调用 AstrBot 的渲染服务（`text_to_image`，底层 Pillow 渲染）把展示内容渲染成图片发送；**渲染失败或服务不可用时自动回退为纯文字**，保证功能不中断。
  - `text` 模式（默认）：维持原纯文字展示，行为不变。
  - 底层新增 `_send_display` 方法统一处理「渲染→发送→失败回退」链路。
- 升级为大版本 v3.0.0：引入渲染展示能力，配置项向后兼容（默认 `text`，不改变既有行为）。

## v2.2.91

- **列表不再展示 sha 前缀**：`/图库` 的列表 / 搜索 / 找标签 / 收藏列表，以及 `comfyui_gallery` 的 list / recall / search 列表，均去掉 `[sha前16位]` 展示，只保留图库编号（序号），列表更清爽。
  - **sha 功能仍保留**：`/图库 取图 <sha前几位>` 等仍支持用 sha 定位，只是列表里不再显示 sha，操作引导以序号为主（提示中仍注明"支持 sha 前几位"）。

## v2.2.90

- **新增收藏列表**：`/图库 收藏列表 [页码]`（或 `/图库 我的收藏`）可单独查看自己收藏的图（★），分页与 `/图库 列表` 一致；管理员可用 `/图库 全部 收藏列表` 看全库收藏。help/usage 文案同步补充。

## v2.2.89

- **彻底隐藏普通用户侧的删除相关文案**：除已注释的删除/回收站/清空/恢复指令外，`/图库 统计` 与 `comfyui_gallery` 的 stats 统计也不再展示「回收站占用」字样，避免向普通用户暴露删除相关概念。管理员 WebUI 不受影响。

## v2.2.88

- **暂时关闭普通用户的图库删除功能**：`/图库` 聊天指令中的「删除 / 回收站 / 恢复 / 清空」已注释屏蔽，普通用户在聊天里无法删除/恢复/查看回收站图片（help、usage 文案同步隐藏）。**管理员使用的 WebUI 删除功能不受影响，保留可删**。
- 说明：此为用户侧策略，属临时关闭，代码以注释保留便于后续重新开启。

## v2.2.87

- **图库操作增加归属权限校验**：图片的修改类操作（打标签 / 删除 / 彻底删除 / 收藏 / 取消收藏 / 恢复 / 公开 / 私有）现在**只有图片所有者（user_id 归属者）和管理员能执行**，其他人无法操作。
  - 此前仅「发图」「改可见性(s公钥分支)」做了归属校验，`tag` 的 sha 分支、`del`、`purge`、`star`、`unstar`、`restore` 完全无校验——尤其 `purge` 可**彻底删除他人图片**，属严重越权漏洞，已修复。
  - 新增 `_can_operate_image`（归属校验：图主 / 管理员 / 无主图仅管理员）与 `_resolve_op_target`（解析编号或 sha 并校验）两个 helper，统一应用于 `/图库` 指令与 `comfyui_gallery` 工具（tag/public/private）。
  - 权限语义：图片**公开**只代表「他人可查看/发送」，不代表他人可修改；无主图（user_id 为空）仅管理员可操作。`/图库 取图` 仍保持「公开图任何人可发、私有图仅本人」的查看语义。

## v2.2.86

- **修复图库列表序号与取图定位不一致**：此前 `/图库 列表` 用全局编号，但 `/图库 搜索`、`/图库 找标签`、`comfyui_gallery` 召回/检索列表用「结果集局部序号 1-N」，而取图（`/图库 取图` / `comfyui_gallery` send）用 `get_by_global_no`（按全局排序定位），导致「列表里看到第 3 张，取图却取到全局第 3 条」，序号对不上。
  - 修复：图库编号统一为「基础过滤（owner/user_id）下、按 created_at DESC + sha256 排序」的**全局唯一编号**（新增 `ImageStore._gidx_rank`）。编号不依赖搜索关键词、标签或会话范围，因此从「列表/搜索/找标签」任何一个入口看到的编号，`get_by_global_no(编号)` 都能无状态定位到同一张图。
  - 所有图库列表（列表/搜索/找标签/comfyui_gallery 的 list/recall/search）统一展示该全局唯一编号 + sha16。
- **列表补充展示 sha16**：`/图库 列表` 之前不展示 sha 但提示「可用 sha 取图」，现在每行展示 `[sha前16位]`，提示与实际可操作项一致；`/图库 取图 <编号或sha前几位>` 两种方式都真正可用。
- 权限语义不变：编号只基于 owner（user_id）隔离，同用户不同会话的图编号口径统一、本人均可取用；`session_id` 仍作为元数据记录。

## v2.2.85

- **修复 comfyui_gallery 取图发送失败**：`_gallery_send_image` 原来直接 `event.send(Image(file=...))` 传裸 `Image` 组件，在 AstrBot 新版（v4.27.x）的 LLM 工具调用场景（`comfyui_gallery` 的 recall/search/send）会报 `'Image' object has no attribute 'chain'`，导致"找到图但发送失败"。已改为 `event.send(MessageChain([Image(file=...)]))`，与 `_send`/`comfyui_draw` 的既有正确用法一致。

## v2.2.84

- **图库列表描述改用用户消息**：发给用户的图库列表（`/图库 列表` / `/图库 找标签` / `comfyui_gallery` 召回与检索）中，图片无标签时，描述由「提示词前 N 字」改为「用户发送的消息（trigger_msg）前 N 字」——因为提示词可能被 Danbooru 翻译成英文标签，对用户不直观，而用户当时的原始消息更易辨认。无触发消息时回退取提示词。新增辅助方法 `_gallery_desc` 统一处理。
- **WebUI 图片详情拆分展示用户与会话**：图片大图详情里，原来把用户名和用户 ID 合并显示为「用户: 小明 · 123456」，现拆分为独立的「用户名」「用户ID」字段，并新增展示「会话ID」（session_id），便于管理员审计图片所属人与所属会话两个维度。

## v2.2.83

- **图库支持备份数据库下载**：控制台「图库」页新增「备份数据库」按钮，点击后把图库数据库（`gallery.db`）下载到本地（文件名 `gallery_backup_<时间戳>.db`），便于备份/迁移。数据经桥接走 base64 构造 Blob 下载，规避 AstrBot 裸路径需登录 token 的问题。后端新增 `GET /gallery/backup` 接口。

## v2.2.82

- **让 `session_id` 过滤真正生效（跨会话配置落地）**：此前 `search`/`count_search`/`get_by_global_no` 收到 `session` 参数后直接忽略（仅兼容签名不参与 SQL），导致 `cross_session=false`（默认）时"仅检索当前会话"的语义没有落地——实际查了所有会话、仅靠 `user_id` 隔离。本次修复：
  - `search`/`count_search`/`get_by_global_no` 在 `session` 非空时新增 `AND session_id=?` 过滤，`cross_session=false` 时 `/图库` 与 `comfyui_gallery` 列表/搜索/计数仅命中当前会话内的图。
  - `get_by_global_no` 新增 `session` 参数，且 `main.py` 中所有按编号取图（取图/打标签/公开/私有/send）调用都传入与列表一致的 `session`，避免"列表带会话过滤、按编号取图却不带"导致的编号错位。
  - 为 `images` 表补 `idx_images_session` 索引，`session_id` 已纳入建表语句（旧库仍由 ALTER 兼容补列）。
- **权限语义保持不变**：`session_id` 仅作为检索范围缩小，不替代权限判断——`owner`（`user_id` 归属）与 `is_public` 过滤始终保留。只有当事人（图库归属的那个 `user_id`）能取到/发送自己的私有图，公开图除外；`session_id` 仍作为来源元数据被记录，供管理员审计展示所属会话。

## v2.2.81

- **严重修复：出图无法归档入库（v2.2.69~v2.2.80 受影响）**：`_do_draw` 主方法中**未定义 `user_id`/`user_name` 变量**，但成品归档（`archive_image`）和参考图归档引用了它们，导致每次归档时抛 `NameError` 被吞掉 → 出图不写库、WebUI 出图日志与图库均看不到、`/图库 列表` 提示"没出过任何图"。
  - 修复：在 `_do_draw` 开头定义 `user_id`/`user_name`（用 `get_sender_id()`/`get_sender_name()`），使成品图、参考图归档正常写入数据库并带上用户标识。
  - 受影响版本用户升级到本版后，后续出图将正常入库。

## v2.2.80

- **修复图库隐私漏洞（老图无主可见）**：此前 owner 过滤含 `user_id IS NULL OR ''` 的「无主图放行」，导致升级前无 user_id 的老图对**所有普通用户**可见（谁都能搜到/看到）。已改为：普通用户只能看到「公开图 + 自己的私有图」，无主老图不对普通用户暴露，**仅管理员（/图库 全部 全库模式）可见**。
- **图片序号改为数据库全局编号**：列表/召回展示的序号不再是「每页局部编号」，而是基于全局排序（created_at DESC）的**稳定全局编号**（`gidx`）。用户直接输入列表里看到的编号即可操作（`/图库 取图 8`、`/图库 打标签 5 合照`、`/图库 公开 3`），编号与 sha 前几位两种方式都支持。
  - 新增 `ImageStore.get_by_global_no(no, owner)` 按全局编号取记录；`search`/`recall_by_tag` 返回结果附带 `gidx`。
  - 指令与 LLM 工具（send/tag/public/private/list/recall）的数字输入全部改用全局编号解析。

## v2.2.79

- **图库命令提示统一用中文 `/图库`**：所有面向用户的提示文本（帮助、用法、翻页、发图、收藏/删除/恢复/清空/公开/私有等）从 `/gallery` 改为 `/图库`，并同步改为中文子命令（如 `/图库 取图`、`/图库 打标签`、`/图库 删除`）。`/gallery` 英文入口仍兼容，但提示优先展示中文。

## v2.2.78

- **图库「全部」全库模式（管理员专用）**：`/图库 全部 列表 [页码]`、`/图库 全部 搜索 <关键词>` 可查看**所有用户**的图片（不受 owner 隔离限制），列表带 `sid` 和 `user_name`，便于管理员审计。普通用户无权使用，会提示"只有管理员可以查看全库图片"。管理员平时仍默认只看自己的图，仅在显式用「全部」命令时才看全库。

## v2.2.77

- **图库列表精简展示**：`/图库 列表` 每条只显示「序号 + 标签（无标签取提示词前10字）+ 工作流 + 出图时间」，不再展示 sha 全称/source/尺寸/use_count/完整 prompt。管理员（`event.is_admin()`）额外显示该图所属会话 `sid`（审计信息）。owner 隔离对管理员同样生效——管理员也只看自己的图，不会全量看所有用户。
- **新增 session_id 字段**：`images` 表加 `session_id` 列，归档（成品/参考图/收藏图）时写入，用于管理员审计展示所属会话。

## v2.2.76

- **修复 /图库 列表分页 TypeError**：`/图库 列表` 调用 `count_search(session=...)`，但 `count_search` 无 `session` 参数导致崩溃。已为 `count_search` 增加 `session` 参数（签名与 `search` 对齐；images 表无 session_id 列，暂不按会话过滤，仅防调用报错）。

## v2.2.75

- **新增图库帮助命令**：`/图库 帮助` 或 `/图库 help` 显示完整的图库指令中文说明（列表/搜索/打标签/找标签/取图/收藏/公开私有/保存/删除回收站/统计等），并附示例。

## v2.2.74

- **图库列表分页**：`/图库 列表` 改为每页 5 条、按页码翻页（`/图库 列表 2` = 第 2 页），并展示「总数量 + 总页数」。列表头部显示"图库（第 X/Y 页，共 N 张）"，底部提示翻页命令。

## v2.2.73

- **图库指令支持中文**：
  - `/gallery` 增加中文别名入口 `/图库`（`filter.command(alias=...)`）。
  - 子命令全部支持中文说法：列表/list、搜索/search、打标签/tag、找标签/findByTag、取图/send、收藏/star、取消收藏/unstar、删除/del、回收站/trash、恢复/restore、清空/purge、保存/save、统计/stats、公开/public、私有/private。
  - 例如：`/图库 列表 5`、`/图库 取图 1`、`/图库 打标签 合照`、`/图库 公开 1`。
  - 未知子命令提示改为中文用法说明。

## v2.2.72

- **修复「引用图片打标签识别不准」**：此前指代消解（/gallery tag 不带序号时）用 `path_of(sha) == 路径字符串全等` 反查，但引用图返回的是 temp 路径、归档图是 gallery/refs 路径，两者目录不同永远不相等，导致反查失败、提示"没找到这张图"。
  - 改为**内容寻址 sha256** 反查：对引用图算 sha256（与归档算法一致），`get_by_sha` 定位图库记录，准确识别引用图对应的图。
  - 若引用图尚未入库（未生成/未收藏过）→ 明确提示"这张图还没入库，请先 /gallery save 或指定序号"。
  - `comfyui_gallery` 工具的 `tag`/`public`/`private` 模式缺省反查同步改为内容寻址。
  - 新增 `ImageStore.sha_of(path)` 公开方法。

## v2.2.71

- **图库新增「公开 / 私有」可见性**：图片默认**私有**（仅本人可检索/发送），可设为公开后其他用户也能检索到并索取。
  - `images` 表新增 `is_public` 列（默认 0=私有，自动迁移）；`search`/`count_search`/`recall_by_tag`/发图归属校验均改为「公开图所有人可见 + 本人私有图/历史无主图」。
  - 指令：`/gallery public <序号/sha>`、`/gallery private <序号/sha>` 设置可见性。
  - LLM 工具 `comfyui_gallery` 新增 `public`/`private`/`tag` 三种 mode，可让 AI 直接设公开/私有、打标签。
  - 打标签（`tag`）也可通过 LLM 工具完成；指令 `/gallery tag` 早已支持。
  - 发图归属校验同步收紧：他人私有图无法通过 sha 前缀发送，公开图可发。

## v2.2.70

- **出图等待超时改为动态累加**：原等待出图的超时是固定值 `draw_timeout`，排队任务越多、排得越靠后的任务越容易在等待时被误判超时失败。
  - 现改为 `timeout = min(max_draw_timeout, draw_timeout + ahead * queue_extra_timeout)`，按前面排队任务数逐任务累加等待时间。
  - 新增配置项：`queue_extra_timeout`（每排队一个任务额外累加秒数，默认取 draw_timeout）、`max_draw_timeout`（动态超时封顶，防无限放大，默认基础超时的 31 倍）。

## v2.2.69

- **图库用户隔离（防串图，重要）**：此前图库的 `search`/`send`/`recall` 等**不按用户过滤**，群聊里任何用户都可能检索/发送到他人保存的图（隐私风险）。本次修复：
  - `images` 表本就含 `user_id` 列，但 `search`/`count_search` 从未用它过滤——现新增 `owner` 参数，按当前用户 `user_id` 过滤（兼容历史无主图）。
  - 指令 `/gallery list/search/send/tag/findByTag/trash` 与 LLM 工具 `comfyui_gallery` 的 `recall/search/send/list` 全部按当前用户过滤。
  - 发图 `_gallery_send_image` 增加归属校验：传 sha 直发（含 sha 前缀）前先确认该图属于当前用户，否则拒绝，堵住"知道 sha 前缀就能取他人图"的漏洞。
  - **修复归档 user_id 恒为空**：原代码用不存在的 `event.user_id` 取用户ID导致归档的图 user_id 全为空（无主图对所有人可见）。已改为 `get_sender_id()`，并给成品图、参考图、收藏图（`archive_user_image`）都正确写入 `user_id`。
  - 修复 `resolve_ref` 对 list 值调 `os.path.exists` 的 TypeError。
  - `recall_by_tag` 增加 owner 过滤并补 `AND deleted=0`。
- **兼容性说明**：升级前已存在的旧图 `user_id` 为空（无主图），本版仍允许所有人检索/发送这些历史图；新产生的图会正确带上用户标识、严格隔离。如需把历史图也收紧，可手动 `UPDATE images SET user_id='<QQ>' WHERE user_id=''` 后生效。

## v2.2.68

- **队列/开始提示改为朋友式平级口吻**：去掉"收到/请稍候/请等待"等请示、卑微感表达，改为像朋友间自然告知（如"在弄了，稍等一下""前面还有 {n} 个，轮到就给你"），让 AI 更有人样、不低三下气。

## v2.2.67

- **队列/开始提示去掉画图导向词**：`_QUEUE_HINTS_GENERATING` 与 `_QUEUE_HINTS_QUEUED` 中原有"正在生成/出图中/任务已提交/入队"等词，对"帮我拍张照"等非画图语境不贴切。已改为通用表达（如"正在处理，请稍候""前面还有 {n} 个在排队"），兼容"画图"与"拍照"等不同触发语境。

## v2.2.66

- **出图相关文案末尾统一加轻量表情**：队列提示（正在生成 / 排队等待）与出图完成小报告末尾补充表情符号（如 ⏳ ✨ ✅ 🖼️ 👍），保持中性风格的同时更有温度、更自然。

## v2.2.65

- **出图排队/开始提示改为中性文案**：`_QUEUE_HINTS_GENERATING`（提交后正在生成）与 `_QUEUE_HINTS_QUEUED`（排队等待）原为萌系"画图"导向（"小画家动笔""给你画上"），不适用于"拍个照给我"等语境。已改为中性表述（如"已收到，正在处理中，请稍候""已排队，前面还有 {n} 个任务"），不预设具体动作、去掉过度颜文字，兼容不同触发语境。

## v2.2.64

- **LLM 工具出图后不再让大模型补话**：`comfyui_draw` / `comfyui_img2img` 出图后 return 给模型的文案，从「请根据你的人设自然回复用户」改为「请用一句话简短收尾即可，不要重复文件信息」，避免大模型在插件已发图 + 固定小报告后仍补述文件信息、措辞不稳定。
- **修复图库占用统计不准确**：
  - 新增 `ImageStore._compute_sizes`：区分「有效占用」与「回收站占用」。回收站（软删除 `deleted=1`）的图文件仍占磁盘，但不应计入有效占用。
  - `/gallery stats` 与 `comfyui_gallery stats` 的 `size_mb` 改为有效占用，并新增 `trash_size_mb`（回收站占用）展示，消除「删进回收站后占用不变」的困惑。
  - `enforce_lru` 改为**优先清理回收站图**（用户已删除，应最先腾空间），再淘汰有效图中非收藏、无标签的旧图。

## v2.2.63

- **出图完成话术改为中性折中文案**：原 `_DRAW_DONE_HINTS` 偏"画图"导向（"画好了""绘制完成"），不适用于"帮我拍个照给我"这类请求语境。已改为 6 条**不预设具体动作**的中性文案（如"好了，这张 {wh}、{size}…"），只客观报尺寸/大小/耗时/时间，兼容"画图"与"拍照"等不同触发语境，仍随机取一、不请求大模型。

## v2.2.62

- **修复「引用图取不到」的根本原因**：`_extract_images` 判断组件类型时用 `str(comp.type)`，而 `comp.type` 是 **str 子类枚举**（如 `ComponentType.Reply`），`str()` 返回 `"ComponentType.Reply"`（带前缀）而非 `"Reply"`，导致 `ct == "Reply"` 永远不匹配，**引用(Reply)分支从未进入**，引用图自然取不到。
  - 修复：改用 `comp.type.value / .name` 判断，并兼容 `"ComponentType.Reply"` 形式，使 Reply / CardImage / Image 三种组件都能被正确识别。
  - 修复后：引用图会走引用消息内嵌图 + `_extract_quoted_images`（`get_msg` 远程拉取）解析；两者都失败且消息确有 Reply 时，回退到「本会话用户最近发的图」。

## v2.2.61

- **进一步修复「引用图取不到」**：
  - `_extract_images` 遍历到引用(Reply)组件时，现在会**显式把该 Reply 组件传给引用消息 API 回退**（`_extract_quoted_images(event, reply_component=...)`），避免 AstrBot 内部二次查找 Reply 失败，提高 `get_msg` 远程拉取被引用消息图片的成功率。
  - `_extract_quoted_images` 增加可选 `reply_component` 参数并透传给 AstrBot 解析器。
  - `_extract_images` 末尾新增兜底：当消息里确实存在引用(Reply)组件但取不到图时，从「本会话用户最近发的图」（`g_last_received` / `g_recent_user_images`）兜底。仅当出现 Reply 才启用，纯文生图不受影响。

## v2.2.60

- **修复指令图生图"引用/最近发的图取不到"**：
  - 根因：纯指令（`/draw` `/img2img` `/画`）被 command/regex handler 拦截后**不进 LLM Agent 流程**，而此前缓存「用户最近发的图」用的是 `on_agent_begin` / `on_using_llm_tool`（仅 Agent 流程触发），导致指令场景下这两个缓存一直是空的，引用/最近发的图兜底失效。
  - 新增 `@filter.event_message_type(EventMessageType.ALL, priority=20)` 钩子 `_capture_user_images_on_message`，在**每条消息（含纯指令）执行前**用高优先级提前缓存消息内/引用图片到 `g_last_received` 与 `g_recent_user_images`。
  - 抽出 `_collect_user_images` / `_record_user_images` 复用取图与缓存逻辑（覆盖消息内图、引用内嵌图、引用 API 回退）。
  - 修正 `/img2img` 兜底优先级：**用户最近发的图**（`g_last_received` / `g_recent_user_images`）优先于**本插件最近生成的图**（`g_last_generated`），并取最近一张。
  - 说明：`/draw` `/画` 为纯文生图入口，**不引入**历史图兜底，避免把纯文生图误判成图生图；它们带图/引用时仍会走 `_extract_images` 自动切图生图。

## v2.2.59

- **新增「跨插件生图对接指南」文档**：明确其他插件若走工具生图应统一接入本插件（一套工作流/LoRA/图库/语言规范），并给出对接方法。
  - 说明 `comfyui_draw` / `comfyui_img2img` 作为 LLM 工具被其它插件直接调用，或通过宿主插件 `tool_call` 后端配置指向本插件。
  - 强调关键点：必须传 `source`（命中 `SOURCE_COMPANION_PLUGIN` 才返回 `{"image_path": ...}` JSON，否则工具自己发图且不回路径）。
  - 以伴侣插件为例给出完整配置映射（`custom_photo_tool_name=comfyui_draw`、`reference_param=image`、`extra_params={"source":"我会永远陪着你"}`、`kind_param` 留空等），并列出通用接入清单与禁止事项。

## v2.2.58

- **内置 Skill「comfyui-draw」补充参数使用要点**：在"你能做什么"后新增"参数使用要点"段落，用规则式（而非清单式）告诉 LLM 各参数何时该填、何时留空——`prompt` 必填、`workflow` 默认不传仅用户要特定画风才传且必先查列表、`image` 有参考图才传、`seed`/`denoise` 用户明确要求才传、其余参数不要求就留空。参数定义本身仍由框架随工具自动注入，Skill 只补充"怎么填"的策略，避免重复与乱传参数。

## v2.2.57

- **修复内置 Skill「comfyui-draw」的 frontmatter 格式**：`description` 原用 YAML 折叠标量 `>-` 多行写法，虽可被 `yaml.safe_load` 解析，但不符 Anthropic Skills 标准（应为单行纯文本）。已改为标准单行 `description`，确保 AstrBot 的 `_parse_frontmatter_description` 稳定解析出技能描述。

## v2.2.56

- **新增内置 Skill「comfyui-draw」，根治 LLM 聊久了忘记怎么画图/忘记工作流**：
  - 新增 `skills/comfyui-draw/SKILL.md`，AstrBot 会从插件内置 `skills/` 目录自动发现并注入。
  - Skill 以"操作手册"形式教会 LLM 三铁律：① 只要用户要新图就必须真调工具（含各种隐晦说法、以及聊久后的延续/催促）；② 指定工作流前必须先调用 `comfyui_workflows` 查真实列表，禁止凭记忆/猜测；③ 按工作流类型选提示词语言——真人/写实（非 Anima）首选中文、动漫/二次元（Anima）必须英文标签化。
  - 由于 Skill 采用渐进式加载（初始只暴露名称与描述，命中画图场景才加载全文），不占满上下文，又能在需要时强制注入完整流程。
  - `build_zip.ps1` 打包清单新增 `skills` 目录，确保 Skill 随插件一起分发。

## v2.2.55

- **强化「画图前必查工作流」约束，缓解 LLM 聊久了忘记工作流**：
  - 在 `comfyui_draw` 工具描述中新增「工作流必查规则」段落：禁止凭记忆/猜测工作流名，每次需要指定工作流时先调用 `comfyui_workflows` 查询真实列表，按用户画风/类型语义匹配后再选；用户完全没指定画风时才可省略交给默认工作流。
  - 收紧 `comfyui_draw` 的 `workflow`、`img2img_workflow` 与 `comfyui_img2img` 的 `img2img_workflow` 参数说明：不再写「大多数情况留空即可」（此措辞诱导模型偷懒不查工作流），改为「用户明确要特定画风时必先查询再填、禁止凭记忆」。

## v2.2.54

- **新增「提示词语言规范」并写入 LLM 工具约束**：
  - 规范：真人/写实工作流（`is_anima=false`）的 prompt 首选中文、除非用户明确要求英文才用英文；动漫/二次元工作流（`is_anima=true`）的 prompt **必须为英文标签化描述**，即使用户用中文描述也要翻译改写为英文 Danbooru 风格标签，不得原样透传中文。
  - 已将上述规范直接写入 `comfyui_draw` 与 `comfyui_img2img` 两个 LLM 工具的 docstring（含 `negative_prompt` 同步遵循），使大模型在每次自动生成提示词时都必须遵守。
  - 新增规范文档 `docs/prompt-language-guide.md`，作为给使用者/管理员/知识库的权威参考。

## v2.2.53

- **补全"画"系中文绘图指令的说明与帮助入口**：
  - `/drawhelp` 帮助文本新增说明：任意中文触发词（画/绘图/绘画/生图/画图/作画/画画）后跟「帮助/说明/怎么用」也会显示帮助。
  - 在 `cmd_draw_wf` 中识别自然语言帮助词（帮助/说明/怎么用/咋用/help），命中时复用 `/drawhelp` 输出。因此「画画帮助」「作图帮助」「绘图帮助」「绘画帮助」等提问都会给出绘图帮助。
  - README 指令区新增「中文绘图指令（画系）」段落：列出 7 个触发词、新语法（工作流名可选、空格分隔）、工作流名≤10字校验、其余参数与 `/draw` 一致、误触发规避规则。

## v2.2.52

- **画系指令：首 token 解析规则收紧**。上一版（v2.2.51）中，若首 token 不是已知工作流会整句当作提示词用默认工作流画图，导致「画 真人 一个女孩」中拼错的「真人」被静默忽略、直接出图，用户无法察觉工作流名写错。
  - 现在：触发词后的首 token **长度 ≤10 且不是已知工作流**时，明确回复「找不到名为「xxx」的工作流。可用工作流：…」并列出全部可用，不再静默当提示词。
  - 首 token **长度 >10**（多半是用户直接写提示词）时，仍按整句提示词用默认工作流出图，避免长描述被误判为工作流名。
  - 已知工作流名照常拆出作为指定工作流。

## v2.2.51

- **重构「画」系绘图指令，规避闲聊误触发**：此前指令语法为 `/画<工作流名> 提示词`，正则 `^[/／]?画\S*` 会把任何以「画」开头且后接非空白的消息（如「画风成熟点，再来」）误判为绘图指令，并回复「工作流是「画风成熟点，再来」，可你还没说画啥呀」。
  - 新语法：`/画 [工作流名] 提示词`——触发词后**必须跟空格**才视为指令，紧贴其它字（如「画风…」）不再触发，直接放给 LLM 正常对话。
  - 触发词扩展为：`画`、`绘图`、`绘画`、`生图`、`画图`、`作画`、`画画`。
  - 工作流名变为**可选**且必须以空格与提示词分隔：首 token 若为已知工作流则拆出作为指定工作流，否则整句当作提示词用默认工作流。
  - 指定工作流不存在时，直接回复「找不到名为「xxx」的工作流。可用工作流：…」并列出全部可用工作流，**不再静默回退默认工作流**；若用 `--wf` 显式指定不存在的工作流同样会报错。
  - 同步更新了 `_WF_HINTS.no_arg` 话术与 `/help` 帮助文本。

## v2.2.50

- **去除绘图话术中的卖萌/卑微腔调**：此前生图完成、工作流提示、各类错误提示里混入了「奴家」「乖」「人家」「好不好嘛」「呜…」「小脾气」「打盹」等自降身段的表述。已全部改为中性、干脆的陈述口吻（如「画好了，尺寸…耗时…秒」「连接不上绘图服务器，请检查服务是否在线」），去掉过多表情符号与撒娇语气。同时把 comfyui_draw 触发时机 docstring 中「不要只用文字答应『我这就画』」改为「不要只用文字承诺会画图」。
  - 注：本次仅改本插件侧的提示语。模型实际回复口吻由陪伴/人格插件决定，不在本仓库范围。

## v2.2.49

- **优化 comfyui_draw 触发时机，解决「要指名道姓才画图」问题**：此前工具 docstring 只列举了「画一只猫」「来张图」这类显式动词，导致用户用延续性说法（「再来点」「续上」「再来几张同款」「换个姿势」「刚才那张重跑」）或催促（「你咋忘了怎么画图了」）时，LLM 只回文字描述、不真正调用工具。
  - 已在触发时机中补充三类必须调用的场景：① 显式动词；② 延续前文画图的请求（即使无「画/图」动词也视为新画图意图）；③ 用户吐槽/提醒没画图（视为催促，必须立即调用）。
  - 新增核心原则：**只要用户想要新图，无论多隐晦都调本工具，绝不用文字复述「我会画 XX」替代真实调用**。
  - 预期效果：减少用户反复强调才能触发画图的情况。

## v2.2.48

- **修复图库详情看不到 Seed**：前端大图弹窗（`anima-console/app.js`）误读字段名 `img.positive_seed`，但后端 `_row_to_dict` 实际返回的是 `seed` 字段，导致 Seed 行永不渲染。已改为正确的 `img.seed`。
  - 背景：种子早已在出图时存入 `images.seed`（`main.py` 调 `archive_image(..., seed=seeds_used[0])`），后端查询与 `gallery/image?meta=1` 接口均正常返回，仅是前端展示字段名不匹配。
  - 现在图库详情弹窗的「Seed」可正常显示，便于复现/对照生成参数。

## v2.2.47

- **图库与出图记录改为翻页式分页**：将此前「加载更多」按钮改为标准的**上一页 / 第 X / N 页 / 下一页**翻页控件（图库每页 40 张、出图记录每页 40 条）。每次翻页替换当前页数据，不再累加。后端 `gallery/search` 与 `records` 均已支持 `page/size` 返回真实 `total`。

## v2.2.46

- **修复「文生图被误判成图生图导致报错」**：`llm_draw` 旧逻辑无条件取图——只要从历史/会话/生成图里捞到一张旧图就判定为图生图，导致用户明明是文生图，却被拿去走图生图工作流、去找 `LoadImage` 节点，而工作流没有该节点就报错。
  - 现在严格区分：**判定图生图的唯一依据 = LLM 显式传了 `image` 参数，或用户本次消息/引用里真的有图**（`_extract_images` 从原始事件取到）。
  - 历史/会话/生成图兜底（`g_last_received` / `g_recent_user_images` / `g_last_generated`）**只在已判定为图生图、但参考图还没进 event 时**用来补图，**绝不让捞到旧图反过来把文生图误判成图生图**。
  - 若判定为图生图但最终没取到任何参考图，**降级为文生图提交**，不再无图硬走图生图工作流。
  - 效果：文生图稳定走文生图工作流不再报错；图生图（本次消息带图 / LLM 传 image）正常取参考图。

## v2.2.45

- **画廊不展示失败项目**：`image_store.search`/`count_search` 检索图库时排除失败记录（`status=1`/`ext='fail'`），图库网格只显示成功生成的图。
- **WebUI 出图记录（日志页）分页**：`get_records` 支持 `page/size` 分页（每页 40 条），并用 `count_records` 返回真实总数；前端出图记录表格新增「加载更多」按钮，滚动累加加载（按 sha 去重）。避免一次拉取几百条记录导致响应慢。

## v2.2.44

- **进一步降低「AI 选错工作流」概率**：`comfyui_draw`/`comfyui_img2img` 的 `workflow`/`img2img_workflow` 参数说明改为**明确引导「大多数情况留空即可，插件自动用默认工作流」**；只有用户明确要求特定画风、且通过 `comfyui_workflows` 查询到确切名称时才传。避免 AI 凭记忆/猜工作流名（工作流靠 `name` 引用，与文件名无关，猜名必失败）。

## v2.2.43

- **改善「AI 总是找不对工作流」的问题**：
  1. `_resolve_workflow` 匹配更宽容：名称匹配增加**大小写不敏感 + 去除首尾空格**（AI 常把 `Default` 写成 `default` 之类）；并保留按文件名（`workflow_name`，带/不带 `.json`）回退。
  2. 工作流找不到时，**报错提示里列出所有可用工作流名**（如 `找不到名为「xx」的工作流。可用工作流：sd、sdxl、manga。`），让用户/AI 一眼看出该传哪个名字。
  3. `comfyui_draw`/`comfyui_img2img` 的 `workflow`/`img2img_workflow` 参数描述加强：必须用 `comfyui_workflows` 查询返回的**确切名称**，禁止凭记忆/猜测，否则会找不到工作流。

## v2.2.42

- **LLM 工具执行异常不再冒泡成 AstrBot 的「调用工具报错」**：此前若 `comfyui_draw`/`comfyui_img2img` 内部有未捕获异常，会直接抛到 AstrBot，用户在对话里只看到笼统的「工具调用报错」，无法定位。现给两个工具加 `_safe_llm_tool` 装饰器：
  1. 任何未捕获异常都被捕获，`logger.error` 打印**完整 Traceback 堆栈**到插件日志；
  2. 工具返回一句可读失败说明（不冒泡），用户看到的不是「报错」而是明确提示。
  - 目的：让「调了工具却出不来图」这类问题的**真实异常原因**浮出日志。若装上后仍复现，请把日志里 `[comfyui_draw] 工具执行异常` 或 `[comfyui_img2img] 工具执行异常` 那一段 `Traceback` 发给作者即可精确定位。
  - 注意：装饰器用 `functools.wraps` 保留 docstring，不影响 `@filter.llm_tool` 解析工具 schema。

## v2.2.41

- **重构 WebUI 图库的图片获取与展示，彻底解决「图库/出图记录图片加载不出来」**。参考成熟实现 `astrbot_plugin_stealer` 的图库方案重构：
  1. **列表接口只返回元数据**：`gallery/search` 不再把任何缩略图 base64 内联进 JSON（此前 v2.2.39 一次内联几十张缩略图，图一多就超时），只返回 `{ images, total, page, size }`。
  2. **新增按需缩略图接口 `gallery/thumb?sha=&size=300`**：单张返回 Pillow 压缩的小尺寸 base64 data URL。
  3. **前端懒加载**：图库卡片/出图记录缩略图改为 `IntersectionObserver`，图片**进入视口**时才经 bridge `apiGet('gallery/thumb')` 拉取单张 data URL，配 **LRU 缓存**（200 张）与占位图。既不走 AstrBot 裸路径（404/401），也不会一次拉几十张图超时。
  4. **分页**：`gallery/search` 支持 `page/size`，前端新增「加载更多」按钮，滚动累积加载，`total` 用真实 COUNT（新增 `image_store.count_search`）。
  5. 大图弹窗沿用经 bridge 拉原图 data_url 的方式。
  - 效果：无论图库多少张图，列表响应轻快，图片滚动到哪加载到哪，不再空白/超时。

## v2.2.40

- **恢复 LLM 绘图工具的高级参数暴露给大模型**：此前 v1.2.5 为"降低空 JSON 概率"曾把 `comfyui_draw`/`comfyui_img2img` 暴露给大模型的参数精简为仅 `prompt/negative_prompt/workflow/img2img_workflow`，导致大模型**无法主动传宽高、LoRA、seed、denoise、参考图**（例如用户要求"画一张 1024x768 的图""固定种子复现"时无从传达）。
  1. `llm_draw` 的 `Args:` 重新暴露 `width(number)/height(number)/loras(array[string])/seed(number)/image(string)/denoise(number)`；
  2. `llm_img2img` 的 `Args:` 重新暴露 `loras(array[string])/seed(number)/image(string)/denoise(number)`；
  3. 二次提取（`_llm_extract_args`）的 spec 与回填逻辑同步补上 `width/height/seed/denoise`，模型空参数时仍能从用户原话兜底提取；
  4. 参数传递链路确认：`llm_draw` 已将 `width/height/seed/denoise/loras` 传给 `_do_draw`（`width or None`、`seed or None`、`denoise if denoise >= 0 else None`），模型传入即可生效。
  - 保留 `prompt` 必填保护：模型未填 prompt 时仍走二次提取/原始消息兜底，避免"参数空洞"死循环。
  - 兼容性：`width(number)`/`loras(array[string])` 等类型均在 AstrBot `SUPPORTED_TYPES` 内，注册校验通过，不影响工具加载。

## v2.2.39

- **修复 WebUI 图库/出图记录图片全部加载不出来（图库空白）**：根因是后端 `gallery_search` / `get_records` 返回的 `thumb`/`thumb_url` 用了**裸路径** `/{插件名}/gallery/image?sha=...`，而 AstrBot 的插件 API 实际挂在 `/api/v1/plugins/extensions/<插件名>/...` 下且需登录 token，浏览器 `<img>` 直连该裸路径 → 404/401 → 图加载不出来。同时大图弹窗 `imageUrl()` 也用了同款裸路径，点开大图同样空白。
  1. 后端新增 `_thumb_data_url`：用 Pillow 把图**压缩到小尺寸（宽 300px）再 base64 内联**成 data URL，前端 `<img src>` 直连即显示——data URL 不走路由、无需 token，且体积小，不会像 v2.2.26 之前那样因一次内联几十张**整图** base64 导致 10s 超时（超时根因是"整图"，不是 base64 本身）。环境无 Pillow 时降级为直接内联原图。
  2. `gallery_search` / `get_records` 改为返回该缩略图 data URL；
  3. 前端大图弹窗 `openImage` 改为经 bridge `apiGet("gallery/image?sha=...&meta=1")` 拉取原图 data URL 渲染，不再直连裸路径。
  - 影响：图库缩略图、出图记录缩略图、大图弹窗均可正常显示。

## v2.2.38

- **修复图生图引用图解析失败时「服务器有图却用不上」**：用户引用本插件之前生成的图做图生图时，引用图走平台 `get_msg` API 拉取，常因协议不支持而失败（"本地读不到"）；但那张图其实就在 AstrBot 部署服务器的 `gallery/` 目录里、路径也已记录在 `g_last_generated[sid]`。此前 `comfyui_img2img` / `llm_draw` 取图兜底**刻意跳过**了本插件生成的图，导致明明服务器有图却取不到。现增加三级兜底：在用户发来的图、历史图都取不到时，回退到**本会话最近 1 张本插件生成的图**（服务器本地 gallery 路径，含存在性校验），限定本会话+最近1张以压低误用旧图风险。典型场景：引用 AI 刚生成的图、平台拉不到引用消息时，直接从服务器取图做参考图。

## v2.2.37

- **修复 v2.2.36 启动报错 `filter has no attribute 'on_message'`**：本版本 AstrBot 的 `astrbot.api.event.filter` 未提供 `on_message` 装饰器（仅有 `on_agent_begin` / `on_llm_request` / `on_using_llm_tool` 等）。将新增的「每条用户消息抓图」钩子由 `@filter.on_message()` 改为 `@filter.on_agent_begin()`——它在本条用户消息进入 LLM 前仅触发一次，event 即为用户原始消息（含图片与引用图），同样能在最早时机把图写入 `g_recent_user_images` 滚动缓存，覆盖前一条消息图与引用图未回填的兜底需求。

## v2.2.36

- **修复图生图取不到「前一条消息发的图」和「引用消息里的图」**：旧实现只在 LLM 工具即将被调用时（`_capture_llm_event`）才去抓图片，而此时 event 已是 AI 自己的回复上下文，往往不含图——导致用户「先发图、AI 回复后说改这张图」这类场景取不到之前的图；引用图又只依赖 `extract_quoted_message_images` API（多数平台返回空）。现改为在**每条用户消息到达时**（`@filter.on_message` 钩子）即捕获该消息里的图片（含引用图），写入新的按会话滚动缓存 `g_recent_user_images`（保留最近 12 张）。`comfyui_draw` / `comfyui_img2img` 在「当前消息 + 引用 + `_last_event` + `g_last_received`」都取不到图时，再回退到 `g_recent_user_images` 最近 1 张，从而覆盖前一条消息图与引用图未回填的情况。

## v2.2.35

- **修复「参考图没填充到工作流」**：旧逻辑只认标准 `LoadImage` 节点（`find_node_by_class(prompt, "LoadImage")`）。但很多图生图工作流用的是非标准图加载节点（如 `LoadImageFromPath` / `LoadImageV2` / `ImageLoader` 等），导致自动查找找不到 → 注入被跳过 / 报错「没有 LoadImage 节点」，参考图没填进去。
  1. 新增 `find_image_loader_node`：优先标准 `LoadImage`，否则按 `IMAGE_LOADER_HINTS` 前缀/全称匹配常见图加载类节点；
  2. 找不到图加载节点时，报错信息会**列出工作流里疑似图加载节点的 id**（如 `39(LoadImageFromPath)`），方便用户在插件配置的 `image_node` 里手动指定键名；
  3. 注意：ComfyUI 前端 LoadImage 节点的 image 下拉框**不显示**通过 `/prompt` API 注入的文件名是正常现象，服务端执行时即用该文件名去 input 目录取图；以日志里「已注入参考图到节点 XX -> 文件名」为准。

## v2.2.34

- **修复「对话里 AI 自动图生图、引用了用户之前发的真实照片」读不到图**：用户引用一条带图历史消息让 AI 改图时，被引用图挂在那条历史消息的 `Reply` 上，AI 调 `comfyui_draw` 时只传 `prompt`+`workflow`、既不带图也不带引用，工具拿到的 event 里 `Reply.chain` 常为空，AstrBot 引用解析器回拉到的又是带签名内网 URL，`convert_to_file_path` 下载失败 → 引用图读不到 → 静默文生图。修复：
  1. 新增 `_download_url_to_temp`：`convert_to_file_path` 失败时，对 http(s) URL（引用图床地址）自带 UA/同域 Referer 兜底下载到本地 `temp/`，并校验内容非空；
  2. `_capture_llm_event` 缓存「会话最近收到图片」时，额外专程解析「引用消息里的图」并落地，确保 `comfyui_draw` / `comfyui_img2img` 的 `g_last_received` 兜底（v2.2.32 引入）能命中用户引用的图；
  3. 全程补充 [取图] 诊断日志，方便下次确认引用图落在哪一步。

## v2.2.33

- **修复图生图提交 ComfyUI 报 400 Bad Request**：注入参考图时把 `[filename, subfolder, type]` 三元组写进了 `LoadImage` 节点的 `image` 输入，但标准 `LoadImage` 在 `/prompt` API 下 `image` 输入期望**字符串文件名**；三元组是节点间连线的引用格式，当单输入框值会直接 400。这是 v2.2.29 把文件名改三元组引入的回归（v1.0.69 当年改字符串后 400 即消失，方向本就正确）。现改回只传字符串文件名——`upload_image` 已把图写到 `type=input` 目录，LoadImage 凭文件名即可在 input 目录找到。注意：v2.2.29 那个 "Permission denied" 是远端 ComfyUI `input` 目录权限问题，与用字符串还是三元组无关，不应因此改格式。

## v2.2.32

- **修复「AI 总结后调图生图但图片没传过来」导致按文生图提交（LoadImage 为空）**：用户先发一张图，AI 用自己的话总结并调用 `comfyui_draw` / `comfyui_img2img` 做图生图时，工具收到的 event 是 AI 的纯文本回复，图片既未被引用也没被带入 event，`_extract_images` 取不到（日志表现为「消息组件共 1 个 -> Plain」「未取到任何参考图，按文生图处理」）。v2.2.31 一刀切删掉历史兜底后，这种合理场景也失败了。现恢复「本会话用户最近发来的图」(`g_last_received`) 兜底——该缓存在 LLM 工具调用前趁图片还在时已由 `_capture_llm_event` 写入，正好覆盖"用户刚发图、AI 随后调用绘图工具"的场景。仍**不回退本插件自己生成的图** (`g_last_generated`)，避免续画/上次出图被误当图生图参考图。

## v2.2.31

- **修复「写入失败记录出错：'NoneType' object is not subscriptable」**：`add_failed_record` 误把字符串 bytes 传给只接受文件路径的 `_sha256_of`（内部 `open(bytes)` 抛异常被吞、返回 None），随后 `None[:16]` 切片崩溃。现改为直接用 `hashlib.sha256(...).hexdigest()[:16]` 计算失败记录的去重键，崩溃消除，出图失败记录可正常写入「出图记录」。
- **修复 AI 误用图生图工作流（用户没发图就图生图）**：`comfyui_img2img` 工具此前在「本次消息/引用都没取到图」时会回退到「本插件历史生成图 / 会话历史收到图」缓存，导致用户纯文字让 AI「改图」却根本没发图时，工具仍带着一张来路不明的旧图跑图生图（表现为「AI 没取图就用图生图工作流」、且常因旧图失效导致无图）。现移除历史缓存兜底，只认 `image` 参数 + 本次消息/引用里的图 + LLM 调用前趁图还在时缓存的 `_last_event`；都没有则明确报错「请先发送一张参考图」，让 AI 自己意识到需要用户先发图，而非静默用旧图出图。

## v2.2.30

- **修复图生图"参考图根本没传上去 / LoadImage 节点为空"（核心取图门控 bug）**：旧逻辑只在 LLM 显式传入 `image` 参数时才去消息里取图；但用户最常见的图生图方式是「直接发一张图 + 一句文字（如『改成水彩风』）」，此时图片作为多模态输入连同文字一起发给大模型，LLM 不会、也不应再传 `image` 参数。结果取图分支被整个跳过，`init_images` 为空，任务以文生图提交，ComfyUI 端 `LoadImage` 节点 `image` 字段保持为空——正是用户看到的"图生图根本没传图片上去"。现改为：只要 `image` 参数没成功取到图，就无条件去本次消息/引用里自动提取图片（含 LLM 工具调用前趁图还在时缓存的 `_last_event` 兜底），一旦取到图即判定为图生图并把参考图注入 LoadImage 节点。仍严格不翻历史缓存（`g_last_received`/`g_last_generated`），避免"再来一张"被误判为图生图。

## v2.2.29

- **修复图生图参考图注入路径错误（导致 ComfyUI 端 `Permission denied: .../input`）**：图生图时插件把上传后的参考图以**裸文件名字符串**注入 `LoadImage` 节点的 `image` 输入，部分 ComfyUI 加载类节点会把裸字符串误解析为 `input` 目录，触发 `av.open` 打开目录的 `PermissionError`。现按 ComfyUI 参考 API 约定改为注入 `[filename, subfolder, type]` 三元组（完整使用 `upload_image` 返回信息），由 ComfyUI 正确拼出文件路径。

## v2.2.28

- **修复「写入失败记录出错：'NoneType' object is not subscriptable」**：`_record_failed` 在出图失败时写失败记录，但工作流名/用户信息取值不够健壮，偶发崩溃。现改为统一安全取法（`_wf_name` 兼容 dict/None/其他类型；用户信息取值防御 event 为 None），并在异常时打印完整栈（`exc_info=True`）+ 参数类型，便于下次精准定位。失败记录不再因崩溃而丢失。
- **降低「任务完成但未找到输出图片节点」误报**：`extract_images` 此前只认 `outputs[...].images`。部分工作流（VideoCombine / AnimateDiff 等）用 `gifs` 字段输出，导致明明出图却被判为无图。现兼容 `images` 与 `gifs`，减少无图误报。

## v2.2.27

- **大图详情面板补充「工作流」字段**：之前只显示类型，缺少生成该图所用的工作流名称。数据库 `images.workflow` 字段本来就有数据（`get_by_sha` 的 `meta` 也已返回），是前端 `openImage` 漏渲染了。现已在「类型」之后追加显示工作流名称。

## v2.2.26

- **图库改为返回图片链接而非 base64 内联（修复超时根因）**：之前 `gallery/search`、`gallery_image`、`recent_records` 都把整张原图 base64 内联进 JSON，图一多响应体爆炸（几十张图可达数 MB~数十 MB），序列化/传输/解析在 10s 内传不完，表现成「搜索超时」。改为：
  - `gallery/image` 用 `file_response` 直接返回图片 binary（浏览器原生 `<img src>` 加载、支持断点、不占 API JSON 体积）；`?meta=1` 时仍返回含元数据 + data_url 兜底的 JSON，供大图弹窗取信息。
  - `gallery/search` 与 `recent_records` 只返回图片 URL（`/astrbot_plugin_comfyui_anima/gallery/image?sha=xxx`），前端列表用 `<img loading="lazy">` 懒加载。
  - 前端大图弹窗 `openImage` 改为直接 `imageUrl(sha)` 立即显示、meta 异步补充，不再等 base64 大图。
- **前端 bridge 容错增强**：候选路径顺序调整为绝对路径（`astrbot_plugin_comfyui_anima/...`）优先，且「路由不存在(404) / 超时 / 网络异常」任一候选失败都继续尝试后续候选，单次超时从 10s 降到 6s，最终失败才抛出并附带全部尝试记录。

## v2.2.25

- **修复「在另一个地址访问时 gallery 搜索超时」的根因**：之前后端路由注册成了 `/<plugin_name>/page/<action>`，前端又硬塞 `page/` 前缀，形成比参考约定多一层的 `/page`。在默认的 AstrBot 后台 iframe 里能侥幸命中，但一旦访问方式 / bridge 版本有细微差异（如在另一地址打开），转发规则对 `page/` 这层失配，请求 hang 到 10s 超时。现对齐 AstrBot 参考《插件 Pages》约定：后端路由改为 `/<plugin_name>/<action>`（去掉 `/page`），前端候选不再加 `page/` 前缀，与其他正常插件完全一致。控制台日志（v2.2.24 加的）保留，便于后续排查。

## v2.2.24

- **增强控制台请求日志（排查「另一个地址访问超时」问题）**：
  - 后端 `webui_api.py` 给所有控制台路由包了请求级日志 wrapper，每次请求打印：实际命中路径、客户端 IP、`耗时(ms)`、返回状态（OK / ERR 及异常信息）。可在后端日志里直接确认「请求到底有没有打到后端、卡在哪」。
  - 前端 `bridgeRequest` 在浏览器 console 打印每次候选路径的尝试：风格(extension/plugins/plugin)、完整 endpoint、耗时、结果（命中 / 路由不存在 404 / 异常）。最终失败时把「已尝试的全部路径」写进错误信息，便于对照实际访问地址。
  - 说明：`gallery/search` 的超时多半是「在 AstrBot 之外的另一个地址（如反代子路径、非 iframe 宿主）打开页面」导致桥接把请求发到了错误的 host/path，请求 hang 到 10s 超时。后端若完全没有对应路径的 OK 日志，说明请求没进后端，应检查反向代理/访问地址；若有 OK 但前端仍超时，则是响应体过大/网络问题。

## v2.2.23

- **`llm_model` 配置改为下拉选择框**：此前是文本输入框，需手动填写 LLM 服务提供商名称/ID。现改用 AstrBot 配置 schema 的 `_special: "select_provider"`，在管理面板里直接以下拉框形式列出 WebUI 已配置的 LLM 服务提供商，无需手动抄写，避免填错；留空项表示沿用 AstrBot 默认对话模型。后端取值逻辑不变（`chat_provider_id` 仍接受 provider 名称/ID 字符串）。

## v2.2.22

- **新增「指定大模型调用工具」配置（`llm_model`）**：部分默认对话模型不支持 Function Calling，导致 AI 调用 `comfyui_draw` / `comfyui_gallery` 等工具时传参全空、出图失败。新增配置项 `llm_model`（可选，填 LLM 服务提供商的名称/ID），插件在工具参数空洞时，会用该指定模型重新理解用户原始指令并补全参数（prompt/keyword 等）。留空则沿用 AstrBot 默认对话模型，行为不变。接入位置：`llm_draw` / `llm_img2img` 的 prompt 兜底分支与 `llm_gallery` 的 search 模式 keyword 兜底分支，统一走新增的 `_llm_extract_args()`（基于 `context.llm_generate(chat_provider_id=...)` 提取 JSON）。

## v2.2.21

- **大图弹窗体验优化**：
  1. 放大大图显示尺寸：图片 `max-width` 从 `min(640px,60vw)` 提升到 `min(900px,78vw)`，弹窗 `max-width` 从 `960px` 提升到 `min(1240px,96vw)`，图片区 `flex:1` 自适应占更大空间，弹窗高度上限提到 `90vh`。
  2. 点击空白/背景区域关闭大图：给 `#imageDialog` 绑定 click，当点击的不是图片、不是信息面板、不是关闭按钮时（即点 backdrop 或图片周围空白）自动关闭弹窗。

## v2.2.20

- **大图弹窗三项体验修复**：
  1. 弹窗在屏幕中居中：`.image-dialog` 增加 `margin:auto`。
  2. 大图信息面板不再空白：后端 `gallery/image` 接口除 `data_url` 外，新增返回该图的完整元数据 `meta`（提示词/尺寸/耗时/用户/触发消息/Seed/状态/收藏等），前端 `openImage` 改用 `data.meta` 填充信息面板。
  3. 出图记录列表的缩略图支持点击查看大图：缩略图加 `data-open` 属性并绑定点击，调 `openImage(sha)`（失败图无真实图片则不绑定）。

## v2.2.19

- **修复图库（非回收站）永远空白的真 bug：`search()` 参数绑定数量不匹配**。`search(trash=False)` 时 SQL 拼成 `AND deleted=0`（硬编码，无占位符 `?`），但代码仍向参数列表 `append(0)`，导致实际占位符数（仅 `LIMIT ? OFFSET ?` 共 2 个）比传入参数（多出一个 `0` 共 3 个）少一个，SQLite 抛 `Incorrect number of bindings supplied` 异常，被 `search` 的 try/except 吞掉返回空数组——于是图库主视图永远空、且日志里出现 `检索失败`。回收站（`trash=True`）用了 `?` 并正确 append，所以反而能查到，这也解释了「出图记录有图、图库空白」的表象。改为仅 `trash=True` 时使用 `AND deleted=?` 并 append 参数，否则硬编码 `deleted=0` 不 append。

## v2.2.18

- **给前端静态资源加版本化缓存破坏**。`build_zip.ps1` 打包时自动给 `pages/anima-console/index.html` 里的 `./app.js` / `./styles.css` 追加 `?v=<版本号>` 查询参数（仅写入 zip，不改动仓库源码），每次发布强制浏览器拉取新文件，避免旧缓存导致「统计有数但图库空白」等假象。

## v2.2.17

- **优化图库空状态提示，区分「库是空的」与「搜索无结果」**：之前无论图库是否为空、是否输入了筛选条件，统一显示「没有找到匹配的图片」，容易让人误以为有 bug。现在未输入任何筛选且图库确实为空时，提示「图库里还没有图片，先让插件出一张图」；输入筛选后仍为空才提示「没有找到匹配的图片」。纯前端优化，不影响数据逻辑。

## v2.2.16

- **修复图库一直空白、回收站点击无反应**：根因是前端 `galSearch()` 解析响应时只认 `data.results` / `data.images`，但后端 `gallery/search` 实际返回的是 `{rows, total}`，导致 `state.galResults` 永远为空数组——图库永远显示空、回收站也永远显示空（看起来像「点击无反应」）。改为兼容 `data.rows || data.results || data.images`。纯前端修复。

## v2.2.15

- **修复 WebUI 一直显示「部分数据加载失败」报错条**：根因是 `.global-error` 样式设置了 `display:flex`，覆盖了元素 `hidden` 属性的默认 `display:none`，导致这个错误条在没有任何错误时也会被强制显示（里面写着占位的「部分数据加载失败。」文案）。新增 `[hidden]{display:none!important}` 通用规则，让所有带 `hidden` 的元素（错误条、回收站角标、日志子面板等）恢复正常隐藏逻辑。纯前端修复，数据与接口无变化。

## v2.2.14

- **图库交互优化 + 回收站（软删除）机制**：
  - **点击图片直接看大图**：取消单独的「放大」按钮，点任意缩略图即打开大图弹窗（`<dialog>`，图片+信息分栏）。
  - **大图弹窗显示图片信息**：SHA、类型(文生图/图生图/参考图/用户收藏)、尺寸、占用大小、出图耗时、出图时间、用户、触发消息、成败状态、收藏、Seed、提示词全文。
  - **回收站（软删除）**：`images` 表新增 `deleted`/`deleted_at`；普通「删除」=移入回收站（保留文件，收藏图不可删）；图库新增「回收站」tab（带未读角标），回收站内可「恢复」或「彻底删除」（二次确认，真删文件+记录）。`stats` 统计排除已删除项并给出回收站计数。
  - 后端新增 `gallery/trash`、`gallery/restore`、`gallery/purge`；`gallery/search` 支持 `trash=1`；`gallery/delete` 改为软删除。
  - 指令新增 `/gallery trash`(查看回收站) / `restore <sha>`(恢复) / `purge <sha>`(彻底删除)；`/gallery del` 改为移入回收站。
  - 未引入第三方组件：受限 iframe 下直接采用原生 `<dialog>` + CSS 实现大图查看器，更稳更轻量。

## v2.2.13

- **「日志」界面改为出图记录为主，并补全图库出图信息**：
  - `images` 表新增字段：`size_bytes`（占用大小）、`cost_sec`（出图耗时）、`user_id`/`user_name`（哪个用户）、`trigger_msg`（触发的消息）、`status`（0 成功 / 1 失败）；旧库自动 ALTER TABLE 迁移补全。
  - 出图成功时 `archive_image` 写入以上字段（耗时=出图开始到归档；大小=文件字节；用户/消息取自 `event`）。
  - 出图失败时（提交失败 / 超时 / 无图）通过 `add_failed_record` 写入一条「失败记录」，含用户、消息、耗时、失败原因。
  - 新增 `webui_api /records` 接口与 `ImageStore.recent_records`：返回结构化出图记录（含缩略图 data_url）。
  - WebUI「日志」页拆分为双 tab：**出图记录**（默认，表格展示 时间/用户/触发消息/尺寸/大小/耗时/状态/提示词/预览，支持搜索与「仅看失败」）与 **运行日志**（原日志）。
  - 图库项现已包含：图片尺寸（w×h）、占用大小、出图耗时、出图时间、触发用户与消息、成败状态。

## v2.2.12

- **修复出图后收不到图片（temp 文件被归档移动后指向失效）**：
  - 根因：`ImageStore.archive_image` 会把成品图从 `temp/` **移动**到 `gallery/`（移动转正），但 `_do_draw` 仍用旧的 `temp/` 路径去 `event.send` / 上报 / 加入会话图列表，导致 `[Errno 2] No such file or directory: '.../temp/....webp'` 与「主动发送图片失败」。
  - 改动：`archive_image` 现返回**归档后的最终路径**（去重命中返回已存在文件真实路径）；`_do_draw` 在归档后用返回值覆盖 `img_path`，使发送、报告、会话最近图均指向真实文件。`archive_user_image` 仍返回 sha（从最终路径反算）以保持 `/gallery save` 等指令兼容；参考图归档处同样反算 sha 回填 `ref_sha256`。

## v2.2.11

- **修复日志界面空白 + “部分数据加载失败”提示**：
  - 后端 `webui_api.get_logs` 在内存环形缓冲 `LOG_BUFFER` 为空（刚重载/尚未产生日志）时，回退读取 `data_dir/webui.log` 文件尾部，保证页面始终能展示历史日志，不再因缓冲为空而显示空。
  - 前端日志默认级别由 `WARN / ERROR` 改为「全部级别」，避免刚打开日志界面因默认过滤而显示为空。
  - `loadLogs` 在真正加载失败时抛出错误，使刷新逻辑能正确把“日志”记入失败项、顶部横幅提示更精准；空结果给出明确提示文案。

## v2.2.10

- **彻底对齐参考插件 astrbot_plugin_private_companion 的前端桥接层（这是空壳/读不到配置项的真正根因，此前一直漏看它的前端写法）**：
  - `getBridge()` 同时查找 `window.AstrBotPluginPage` **和 `window.parent.AstrBotPluginPage`**：插件页面在 AstrBot 后台以 iframe 嵌入，桥接对象挂在 parent 上。旧实现只查 `window`，导致 iframe 内 bridge 为 null → 配置/日志/画廊全部加载失败。
  - 移植 `bridgeRequest` + `bridgeEndpointCandidates`：对同一 endpoint 依次尝试 6 种路径风格（page/bare/slash/full/fullSlash/cached 含与不含插件名），命中 404/「未找到路由」自动换下一个候选，不再依赖单一前缀写法。
  - 移植 `normalizeResponse`：把后端返回值统一为 `{success, data, error}`，前端只取 `data`，彻底消除此前私有 `{status,data}` 协议与框架解包不一致的问题。
  - 删除旧的重复 `getBridge`（只查 window、最多 8s 轮询）与全局 `bridge` 变量，统一走 `getPageBridge()`。
  - 后端 webui_api.py（v2.2.8 起的 `astrbot.api.web` + `json_response(value)` 写法）与这套前端完全兼容：json_response(value) → normalizeResponse 包成 {success:true,data:value}。

## v2.2.9

- **打包修复：从 build_zip.ps1 的 `includeList` 中移除 `workflow` 目录**。仓库根 `workflow/*.json` 只是默认/参考工作流样例，插件运行时工作流来自 `data_dir/workflow/`（main.py 的 `self.workflow_dir.mkdir` 自建），不应把样例打进插件包，避免污染用户 data_dir 或造成路径混淆。
- **前端诊断增强**：给 `apiGet/apiPost` 加 10s 超时（`Promise.race`），接口 hang（路由未注册/插件未重载）时不再永远停在「正在读取…」空壳，而是抛出明确错误（如「GET config 超时…可能后端路由未注册或插件未重载」），便于定位。
- 说明：webui_api.py 维持按参考文档 plugin-pages.md 的 `astrbot.api.web` 写法（v2.2.8）。若刷新后页面显示「超时」红字，说明当前运行的插件实例未重载到新版本（请重载/重装插件）；若显示「读取配置失败：xxx」，则 xxx 即为后端真实报错，可据此定位。

## v2.2.8

- **彻底按 AstrBot 参考文档（docs/zh/dev/star/guides/plugin-pages.md）重写 `webui_api.py`，纠正此前所有猜测式写法**：
  - 后端改用 `from astrbot.api.web import request, json_response, error_response`，不再暴露 Starlette / Quart / FastAPI 原始请求对象（文档明确要求）。
  - handler 不再声明 `request` 参数，请求数据统一用模块级 `request`（如 `request.query.get("x", 20, type=int)`、`await request.json(default={})`）。
  - handler 返回 `json_response(value)` / `error_response(msg)`，不再返回 `JSONResponse`/`Response`。bridge 的 `apiGet/apiPost` 会把响应体原样 resolve 为 value 本身，前端无需再解包 `{status,data}`。
  - 路由前缀保持含插件名 `/<plugin_name>/page`（v2.2.7 已确认，本轮沿用并补充文档佐证）。
- **前端 `app.js` 同步修正桥接调用**：
  - `apiGet/apiPost` 增加 `_unwrap`，把后端 `error_response` 返回的 `{status:"error",message}` 形态转为异常，调用处统一走 catch。
  - `loadLogs` 取值由错误的 `data.logs` 改为 `data.lines`（后端返回 `{lines,total}`）。
  - 配置/图库/schema 等接口现在直接拿到解包后的数据本身，不再误判 `data.results/data.images`。
- 文档关键结论：插件 WebUI 路由必须由 `context.register_web_api(path, handler, methods, desc)` 注册；路径是相对插件页面的路径；请求/响应统一走 `astrbot.api.web`，不要混用框架原生对象。

## v2.2.7

- **纠正 v2.2.6 关于「路由前缀应为相对路径」的错误结论——这正是 WebUI 一直加载中、读配置读一年、图库无数据的根因**。重新核对伴侣插件 `astrbot_plugin_private_companion/page_api.py`：其 `PAGE_API_PREFIX = f"/{PLUGIN_NAME}/page"`，前端 `HTTP_API = "/astrbot_plugin_private_companion/page"`，**路由必须含插件名**。AstrBot 的插件页面桥接会把前端请求拼成 `/api/plugins/extensions/<plugin_name>/page/<endpoint>`，后端也必须按含插件名的完整路径注册，否则全部 404 → 前端永远转圈、读不到配置、图库空。现把 `webui_api.py` 的 `prefix` 改为 `f"/{PLUGIN_NAME}/page"`（新增 `PLUGIN_NAME` 常量），修复后配置/图库/日志三个接口全部正常返回。
- **修复图库数据库 `image_store.py` 缺失 `import json` 的致命 bug**：原文件在模块最底部才 `import json`，而 `archive_image` 在顶部逻辑里就调用 `json.dumps`，导入顺序导致 `NameError`，图库写入与检索全部崩溃。现已把 `import json` 提到标准位置（模块顶部），删除底部重复导入。

## v2.2.6

- **修复 WebUI「页面一直在加载中、没数据」的真正根因（两次误判后的实锤）**。
  通过阅读 AstrBot 源码 `astrbot/dashboard/asgi_runtime.py` 的 `call_request_view` / `bind_quart_request_context` 确认：**宿主在调用 web_api handler 时，只通过路由占位符传参，从不向 handler 传递 `request` 参数**，而是把 Quart 全局 `request` 绑定到当前上下文。因此：
  1. 之前的 handler 全部把 `request: Request` 声明为函数参数，宿主调用时缺少该参数 → `TypeError: missing required positional argument 'request'` → 所有接口 500/挂起 → 前端永远拿不到数据、一直转圈。现改为去掉 `request` 参数，改用 `from quart import request` 的全局对象（`request.args` / `await request.get_json()`），与伴侣插件 `astrbot_plugin_private_companion/page_api.py` 的写法一致。
  2. 路由前缀回退为**相对路径** `/page`（不含插件名）：伴侣插件所有路由均为相对路径 `/overview`、`/config/...` 且正常工作，说明 AstrBot 按插件名前缀匹配，无需在 path 里写插件名。v2.2.5 加回插件名前缀属于误判，本次回退。
  3. 图库列表 `gallery/search` 直接返回每张图的 `data_url` 缩略图（前端 `img.src` 直接用，不再依赖外部路径或二次请求），避免缩略图裂图与多次请求导致的"加载中"观感。前端卡片渲染相应改为直接使用 `img.thumb`。
  4. `bridge.ready()` 增加 3s 超时保护，避免极端情况下卡在"正在连接…"。

## v2.2.5

- （误判记录，已在 v2.2.6 回退）曾误以为 v2.2.2 缺插件名前缀导致 404；实为方向判断错误。路由前缀在 v2.2.6 恢复为相对路径。

## v2.2.4

- **重写 WebUI 两大核心功能，使其真正可用**：
  - **配置编辑器基于 `_conf_schema.json` 重写**：原来把 config 当黑盒拍平成几十上百个裸输入框（卡死、无说明、保存不了）。现改为读取插件配置 schema，按字段类型结构化渲染：分组（section）、嵌套对象、布尔开关（switch）、数字+滑块联动（slider）、多行文本，以及 `template_list` 类型（ComfyUI 服务器列表 / LoRA 库 / 工作流列表）支持可视化增删条目。每个字段展示 description 与默认值 hint，修改即标脏、可一键保存。保存时按 schema 结构构造完整 config 回传（`/config`，body 为 `{config: ...}`）。
  - **图库管理真正可用**：修复了搜索参数名错误（`q` → `keyword`，与后端 `/gallery/search` 对齐）导致搜索无效的问题；进入图库视图自动加载列表（缩略图走 `data_url`，不依赖外部路径）；支持按关键字/类型/仅收藏筛选、点击放大预览（含 prompt、参数、LoRA、种子、来源等元信息）、收藏/取消收藏、删除（带确认弹窗）。
  - 后端新增 `/schema` 接口返回 `_conf_schema.json`；`/gallery/search` 增加 `offset` 分页参数（image_store.search 同步支持）。

## v2.2.3

- **移除 WebUI 中多余的「调试」模块（连 ComfyUI 服务器的功能）**。该模块是之前自行添加的画蛇添足：列出 ComfyUI 服务器、`/servers` 与 `/test_server` 路由、以及「测试连接」按钮。ComfyUI 连通性本应由插件自身运行验证，不应在控制台里让人手动连服务器。现前端删除调试视图/导航/相关代码，后端删除 `servers`、`test_server` 两个路由与 `aiohttp` 依赖。控制台仅保留配置、日志、图库三块。

## v2.2.2

- **修复 WebUI「正在连接…/桥接不可用/部分数据加载失败/按钮全部点不了」的根因**。
  - 后端路由前缀错误：`webui_api.py` 的 `register_web_api` 路径里多写了插件名（`/{plugin_name}/page`），而 AstrBot 的 bridge 会自动拼接 `/api/plugins/extensions/<plugin_name>/` 前缀，导致最终请求变成 `/api/.../<plugin_name>/<plugin_name>/page/...` 双重插件名而 404。现改为相对路径 `/page`，前端 `page/config` 即可正确命中。
  - 前端 bridge 获取时机错误：原代码在脚本顶层 `const bridge = window.AstrBotPluginPage` 立即取值，但 AstrBot 的桥接对象由宿主异步注入，若脚本先于注入执行，`bridge` 即为 `undefined`，直接走进"桥接不可用"死路、所有按钮绑不上事件。现改为 `getBridge()` 轮询等待（最多约 8 秒），对齐伴侣插件 / get_px 的标准写法。
  - 加载过程中状态栏明确显示"正在连接…"，就绪后切换为"已就绪"。

## v2.2.1

- **修复 WebUI 所有按钮无响应、数据不加载的问题**。根因是 `app.js` 中 `apiGet`/`apiPost` 的 endpoint 缺少 `page/` 前缀。后端 `webui_api.py` 的路由注册在 `/{plugin_name}/page/` 下，但前端直接调用 `bridge.apiGet("config")` 时，AstrBot bridge 拼出的完整路径是 `/api/plugins/extensions/<plugin_name>/config`，与实际路由 `/api/plugins/extensions/<plugin_name>/page/config` 不匹配。本版在 `apiGet`/`apiPost` 中自动补齐 `page/` 前缀，对齐后端路由。
- 同时简化了 bridge 返回值的解包逻辑，去掉冗余的 `status` 字段判断（bridge 已自动对 `{status:"ok",data}` 解包为 `data`，对错误自动 reject）。

## v2.2.0

- **WebUI 控制台全面重写**，对齐 `astrbot_plugin_get_px`（画境拾珍）的专业风格：
  - **三文件分离**：`index.html`（页面骨架）+ `styles.css`（完整样式）+ `app.js`（业务逻辑），告别单文件内联的混乱。
  - **CSS 变量体系**：支持亮色/暗色自动切换（`prefers-color-scheme: dark`），统一色调与间距。
  - **原生 `<dialog>` 弹窗**：确认对话框与图片放大预览均使用 `<dialog>` 元素，不再使用简陋的 `alert`/`confirm`。
  - **Toast 通知**：操作反馈改为底部浮动 Toast，不打断用户操作流。
  - **IIFE 模块化**：`app.js` 采用 IIFE + `state` 对象管理模式，与参考插件一致的编码风格。
  - **`_page.json`**：新增页面元信息（title + description），AstrBot Dashboard 可读取显示友好标题。
  - 四个功能模块保持不变：配置 / 日志 / 调试 / 图库，但 UI 焕然一新。

## v2.1.7

- **修复 zip 包路径分隔符导致 Linux/Docker 下目录变文件名的严重 bug**。`Compress-Archive` 在 Windows 上打包时使用反斜杠 `\` 作为 zip 内部路径分隔符，而 AstrBot 运行在 Linux 上时，Python 的 `zipfile.extractall()` 原样保留 `\`，导致 `pages\anima-console\index.html` 被解压为单个文件而非目录层级。本版重写 `build_zip.ps1`，弃用 `Compress-Archive`，改用 `.NET ZipFile` 手动构建 zip，强制所有路径使用正斜杠 `/`，确保跨平台兼容。
- 此前因此 bug 导致 `pages/` 目录在 Linux 部署时完全不可用，Dashboard 自然无法发现 WebUI 入口。

## v2.1.6

- **修复 `ModuleNotFoundError: No module named 'image_store'/'webui_api'`**。AstrBot 以 package 方式加载插件时，`sys.path` 不包含插件目录，导致 `from image_store import ImageStore` 这种绝对导入失败。改为优先使用 `from .image_store import ImageStore` 相对导入，回退兼容绝对导入。受影响的导入：`ImageStore`、`SRC_REF`、`SRC_USER`、`SRC_GEN`、`LOG_BUFFER`、`register_web_api`。
- 该 bug 导致图库（`ImageStore`）和 WebUI 控制台（`webui_api`）在插件加载时全部初始化失败，是之前"看不到画廊目录 + 看不到 WebUI 入口"的真正根因之一。

## v2.1.5

- **图库初始化增加目录路径日志**：插件启动时打印 `data_dir`、`gallery/`、`refs/`、`gallery.db` 的完整路径，方便排查"看不到画廊目录"的问题。
- 图库目录 `gallery/YYYY-MM/` 与 `refs/YYYY-MM/` 在 `ImageStore.__init__` 中通过 `mkdir(parents=True, exist_ok=True)` 自动创建，**无需提前在仓库里放置空目录**。若重启后仍无目录，请检查 AstrBot 日志中 `[init] 图库已就绪` 或 `[init] 图库初始化失败` 的输出，定位具体原因。

## v2.1.4

- **修复打包脚本 `build_zip.ps1` 因相对路径导致 `pages/` 目录漏打包的 bug**。原脚本 `Compress-Archive -Path "pages"` 依赖当前工作目录，若脚本在非插件根目录下执行则找不到目录，导致 zip 包中缺失 `pages/`，Dashboard 自然看不到 WebUI 入口。现改为全部使用基于 `$PSScriptRoot` 的绝对路径 + `-LiteralPath`，确保任意位置执行都能正确打包。同时补充了之前漏掉的 `workflow/` 目录。
- 升级后请重新上传 zip 安装，重启 AstrBot 即可在插件卡片上看到「打开WebUI」按钮。

## v2.1.3

- **严格对齐 AstrBot 参考插件页面文档与伴侣插件**，重写 Dashboard WebUI 的桥接与接口协议：
  - 前端改用参考标准用法 `window.AstrBotPluginPage`（无需手动引入 SDK），初始化先 `await bridge.ready()` 再发请求；`apiGet`/`apiPost` 的 endpoint 使用插件内相对路径，由 bridge 自动拼 `/api/plugins/extensions/<plugin_name>/` 前缀并携带鉴权。移除自造的 `window.parent` 回退与裸 `fetch` 回退。
  - 后端返回值统一为 bridge 协议格式 `{"status":"ok","msg","data"}` / `{"status":"error","msg"}`（原自定义 `success` 字段已废弃）。bridge 对 `ok` 自动解包为 `data`，对 `error` 自动 reject。
  - 图库图片接口由二进制 `FileResponse` 改为返回 `data_url`（base64 内嵌 JSON），前端 `img.src = data_url` 直接渲染。原因：bridge 下的 `apiGet` 按 JSON 解包，二进制响应无法被正确处理，伴侣插件同样采用 `data_url` 方案。
  - 详见参考文档：https://astrbot.app/dev/star/guides/plugin-pages.html

## v2.1.2

- **修复 WebUI 在 Dashboard iframe 中打不开/空白的问题**。根因是页面加载时 `AstrBotPluginPage` 桥接对象尚未注入，且 iframe 场景下桥接挂在父窗口。本版对齐伴侣插件 `astrbot_plugin_private_companion` 的做法：
  - `getBridge()` 增加 `window.parent.AstrBotPluginPage` 回退（iframe 中 bridge 在父窗口）。
  - 新增 `waitForBridge()` 轮询等待（最多 2.5s），所有 `apiGet`/`apiPost`/`apiImageBlobUrl` 调用前先等待桥接就绪，避免首屏请求直接走裸 `fetch` 导致 401/404。
  - 初始化流程改为 `await waitForBridge()` 后再 `loadCfg/loadLogs/loadGalStats/galSearch`，确保从 AstrBot 后台打开时能正常携带鉴权加载数据。
- 入口位置不变：AstrBot Dashboard → 「插件」列表 → 点开本插件 → 页面 Tab（即 `/pages/astrbot_plugin_comfyui_anima/anima-console/`）。重装后若仍未出现，请重启 AstrBot 重载插件。

## v2.1.1

- **修复 WebUI 前端无法调用后端 API 的问题**。上一版（v2.1.0）前端错误地使用了 `bridge.fetch()` 接口，而 AstrBot 页面 bridge 实际提供的是 `window.AstrBotPluginPage.apiGet(endpoint, params)` / `apiPost(endpoint, body)`（父窗口自动拼 `/api/plugins/extensions` 前缀并携带 Dashboard 鉴权）。本版重写为正确的 bridge 调用方式，并针对图片 `<img>` 无法携带鉴权头的问题，改用 `apiGet` 拉取二进制再转 `blob:` URL 渲染缩略图。若 bridge 不可用则回退到裸 `fetch('/api/plugins/extensions' + endpoint)` + `localStorage` 中的 `astrbot_token`。
- **说明入口位置**：WebUI 页面入口不在「设置」里，而是在 AstrBot Dashboard 的「插件」列表 → 点开本插件 → 页面 Tab（即 `/pages/astrbot_plugin_comfyui_anima/anima-console/`）。若重装后仍未出现，请确认插件已重新加载/重启 AstrBot。

## v2.1.0

- **新增 Anima 控制台 WebUI（大更新）**。参考 `astrbot_plugin_private_companion` 的页面机制，在 `metadata.yaml` 的 `pages:` 声明 `anima-console` 页面（AstrBot 自动挂载到 `/pages/astrbot_plugin_comfyui_anima/anima-console/`），并新增后端 `webui_api.py` 与前端点 `pages/anima-console/index.html`。控制台包含四个模块：
  - **配置**：在线读取/编辑/保存 `_conf_schema.json` 对应的插件配置（JSON 编辑器，保存即生效）。
  - **日志**：实时读取插件运行日志（内存环形缓冲 + `data_dir/webui.log`，支持自动刷新、行数选择）。
  - **调试**：列出已配置的 ComfyUI 服务器并一键测试连通性（调用 `/system_stats`，附带节点数）。
  - **图库**：图库统计（成品/参考/用户/收藏/带标签数量与体积）、关键词+类型+仅收藏检索、缩略图预览、点击放大、收藏/取消收藏、删除。
- 在 `main.py` 安装日志镜像 handler（环形缓冲 + 滚动文件），并在 `initialize` 注册、`terminate` 卸载 WebUI 路由。
- 打包脚本新增 `pages/` 与 `webui_api.py`、`image_store.py` 进包（之前 zip 漏打包 `image_store.py`）。

## v2.0.1

- **打包流程加固：禁止撞版发布**。在 `build_zip.ps1` 中新增版本重复检测——若 `dist/` 下已存在同一版本号的 zip（如本次的 `astrbot_plugin_comfyui_anima_v2.0.1.zip`），脚本直接报错退出，强制开发者先升版本号再打包，避免"改了配置/代码却用旧版本号重打、与已发版本撞版"的问题（此问题曾在 v2.0.0 配置样式修正时复现）。规则：任何改动在打包前都必须先在 `metadata.yaml` 升版本号、并在 `CHANGELOG.md` 追加对应条目。

## v2.0.0

- **重大版本：新增 SQLite 图库（gallery）与语义标签召回**：把生成的成品图、图生图参考图、以及用户在聊天里发来/收藏的图，按内容寻址（sha256[:16]）永久归档到数据目录下的 `gallery/YYYY-MM/` 与 `refs/YYYY-MM/`，写入 SQLite（`gallery.db`）便于检索。本次升级为 2.0.0 主要即因引入此全新能力模块。
  - 新增 `image_store.py`：`ImageStore` 负责建表、`archive_image`/`archive_user_image`（移动转正、内容寻址去重）、标签增删查、按提示词 LIKE 检索、按语义标签召回、LRU 容量淘汰（收藏/带标签图永不淘汰）。
  - `_conf_schema.json` / 配置页新增 `gallery` 块：`enabled`、`max_total_mb`、`cross_session`、`keep_temp_hours`。
  - `_do_draw` 落盘后自动归档成品图（补采 LoRA 列表、真实宽高、seed、denoise、图生图参考图 sha256）；图生图参考图同时归档到 `refs/`。
  - 新增指令 `/gallery`：`list` / `search` / `tag` / `findByTag` / `send` / `star` / `unstar` / `del` / `save` / `stats`。`tag`/`save` 不指定图时按「上条消息的图 > 本会话生成 > 本会话收到」指代消解取「这张图」；`findByTag`/`recall` 命中多张时列出让用户选。
  - 新增 LLM 工具 `comfyui_gallery`（mode: recall/search/save/send/list/stats），支持「把我们的合照发我」「收藏这张，标签叫合照」等自然语言。模型只做语义路由，图片由插件本地 `event.send(Image(file=绝对路径))` 代发，模型全程不接触文件路径。
  - 明确边界：`comfyui_draw` 永远只生成新图、绝不复用旧图；发旧图/找某类图/收藏走 `comfyui_gallery`。`comfyui_gallery` 已加入 `required: ["mode"]`，避免空参数调用。
  - `temp/` 仅作下载中转，成品图经 `os.replace` 移动转正，不重复占空间；`_cleanup_temp` 顺带按 `keep_temp_hours` 与 LRU 触发清理。
  - 详见 `README.md` 的「图片画廊与语义标签（gallery）」章节。
  - 配置样式修正：`_conf_schema.json` 的 `gallery` 配置块补全 `hint` 字段（区块说明与子项说明），并将子项的长说明从 `description` 移到 `hint`，对齐 AstrBot dashboard（V4 渲染）规范——`description` 仅作短名称、`hint` 作说明文字，避免面板里该区块说明缺失、子项名称过长的问题。

## v1.2.5

- **精简 LLM 绘图工具的可见参数，降低模型吐畸形/空 JSON 概率**：`llm_tool` 的 JSON schema 完全由 docstring 的 `Args:` 段生成，而 deepseek 等模型在参数较多（尤其 `loras` 数组、`image` URL）时极易产出空串或非法 JSON，被 `openai_source` 兜底成 `{}` 并报「解析参数失败」。现从 docstring 中移除非核心参数（width/height/loras/seed/source/image/denoise），仅保留 prompt/negative_prompt/workflow/img2img_workflow，这些高级项改由函数默认值与内部逻辑处理。同时给 `prompt` 加上「必填、不要包裹自然语言」的强约束措辞。配合 v1.2.3 的 `event.message_str` 兜底与 v1.2.4 的 schema `required` 补丁，三重保障。
- 注意：函数签名保持不变（参数均带默认值），仅收缩了暴露给模型的 schema，内部逻辑不受影响。

## v1.2.4

- **根治 LLM 工具「参数传不进去」问题（核心修复）**：顺着 AstrBot 源码定位到根因——`llm_tool` 装饰器仅靠 docstring 生成 schema，不会标记 `required`，导致 `comfyui_draw`/`comfyui_img2img` 的全部参数对模型都是可选的；模型常以空 `{}` 调用工具，且模型返回的非合法 JSON arguments 被 `openai_source` 兜底成 `{}`，最终 `prompt` 永远为空、反复失败。现于插件 `initialize()` 中遍历全局 `llm_tools`，手动给 `comfyui_draw`/`comfyui_img2img` 的 schema 补 `required: ["prompt"]`，强制模型必填 prompt。配合 v1.2.3 的消息文本兜底，双层保障。
- 注：此前 v1.2.2 给 `prompt` 加默认值无效，正是因为 schema 由 docstring 生成、不读签名默认值；本版从 schema 层修复。

## v1.2.3

- **`comfyui_draw` / `comfyui_img2img` 增加 prompt「参数空洞」兜底**：日志发现模型有时把画面描述写进思考链却未填入 tool_call 参数，导致 LLM 反复以空 `{}` 调用工具、陷入「空参数→报错→重试→空参数」死循环。现当 `prompt` 为空时，自动从用户原始消息文本（`event.message_str`）兜底取描述（剥离 `/draw`、`/img2img` 等触发词），仅在消息也无内容时才返回友好提示。真人自然语言对话（如「画一只猫」）即使模型忘记填参数也能正常出图。

## v1.2.2

- **修复 LLM 工具 `comfyui_draw` / `comfyui_img2img` 因 `prompt` 无默认值而报错 `missing 1 required positional argument: 'prompt'`**：AstrBot 的 LLM 工具框架在按位置/JSON schema 绑定参数时未能正确传入 `prompt`，导致 AI 对话触发绘图直接失败。现给两个工具的 `prompt` 补上默认值 `""`，并在函数体开头校验为空时返回明确的友好提示（而非崩溃）。`comfyui_img2img` 同样存在该隐患，一并修复。

## v1.2.1

- **修复 LLM 工具（AI 对话）出图后用户看不到图**：`comfyui_draw` / `comfyui_img2img` 原本在原生对话下仅把图片节点 `return` 给 LLM 工具框架，而 LLM 工具的返回值只会作为文本结果回传给模型、不会被框架渲染成图片发给用户，导致生图成功但聊天里没有图。`/draw` 指令因走命令管线 yield 节点能正常出图，暴露出两条路径的不一致。修复：原生对话（不带 `source`）时改为主动 `await event.send(...)` 把图真正发到聊天，再回一句中性文本给模型。带 `source` 的伴侣插件场景维持 JSON 返回路径由调用方发图，不重复发送。
- **LLM 生图成功/失败的话术改为中性事实、交由模型按人格回复**：出图成功后原本写死「图片已生成，请查看上面奴家发出来的图~」、失败后写死「呜…这次画图好像出了点小状况…」等卖萌提示，等于插件替模型说话、人格被固化。现改为中性事实陈述（如「绘图已完成，图片已发送给用户。请根据你的人设自然回复用户」），让模型依据自身人设组织回复；同时不再回传本地路径等内部信息给模型，避免经模型转述泄露给用户。

## v1.2.0

- **新增：出图完成后的贴心小报告**：图片生成并发送后，会用随机的萌系口吻向用户汇报本次出图的「文件生成时间 / 像素尺寸 / 文件大小 / 生图耗时」。共 6 条文案随机取一（如「好啦好啦，画好咯…尺寸 768×768、文件 1.2 MB，耗时 12.3 秒～」），避免每次一个样。
  - 像素尺寸优先用 Pillow 读取真实图片；环境未装 Pillow 时自动降级为本次请求的宽高（新增可选依赖 `Pillow>=10.0.0`，缺失不报错）。
  - 报告发送失败不会影响已生成的图，仅记一条 warning 日志。

## v1.1.9

- **修复 AI 对话路径（`comfyui_draw`）的"误翻历史图"回归**：v1.1.7 移除了 `_extract_images` 的历史兜底，但为 `comfyui_draw`（AI Agent 自主 tool_call 主路径）保留了"LLM 要求图生图时回退 `g_last_generated`/`g_last_received`"的兜底。该兜底在 AI 对话场景会跨消息残留——只要会话中途发过图、或本插件刚生成过图，LLM 一旦触发图生图参数，就从历史里捞图，导致两个典型问题：
  - 纯续画（如"再来一张"）被误判为图生图，反过来找用户要参考图；
  - 工作流被错误切到 `default_img2img_workflow`（如"动漫"突然变成"真人"图生图）。
  - 修复：彻底删除 `comfyui_draw` 中基于历史缓存的兜底取图。`is_img2img` 现在**仅**由"本次请求真正携带的图"决定——即 LLM 传入 `image` 参数、或本次消息/引用里附带图片。除非用户明确要求图生图，否则一律按文生图处理，不翻任何历史消息。

## v1.1.8

- **强化图生图取图校验，规避"每次下载都失败"**：`_image_to_local_path` 在原有"路径存在"校验之上，新增**图片有效性校验**（非空 + 合法扩展名或文件头魔数 PNG/JPEG/WEBP/GIF/BMP）。此前 `convert_to_file_path` 有时会把"下载到错误页/空文件"也当成成功返回路径，导致上层误判 `got_explicit_image=True`、进而跳过当前消息里真正可用的图、最终落到历史兜底。现在此类无效文件一律视为下载失败并回退到消息内真图。
- **工具描述新增"禁止 get_message_detail 回拉原始消息"提示**：在 `comfyui_img2img` 工具 docstring 明确告知调用方——若用户已在当前消息里附带图片，直接把该图传入即可，**不要**调用 `get_message_detail` 之类接口去回拉"原始消息"再重新下载图片：回拉到的原始图片 URL 通常无法在本机直接下载（带签名时效/内网地址），既耗时又必然失败，而当前消息里的图已可直接使用。
  - 注：`get_message_detail` 的调用本身发生在伴侣插件 `astrbot_plugin_private_companion` 侧，本插件无法从根源禁止，仅能通过工具描述约束其 Agent 行为；伴侣插件侧不做改动。

## v1.1.7

- **修复 v1.1.6 引入的回归：纯文生图指令被误判为图生图**。根因是 `_extract_images`（取图方法）里原本内置了「引用消息取不到图时回退本插件历史生成图 `g_last_generated`」的兜底，而该方法被所有指令共用（含 `/画`、`/draw` 等纯文生图）。导致 `/画动漫 美女` 这类无图指令也拿到了 5 张旧生成图，`is_img2img` 被误判为真、整张画变成图生图并可能被吞事件。
  - 修复：从 `_extract_images` 移除该兜底，使其**只返回消息内真实存在的图片**（消息内 / 引用内 / 卡片），绝不回退历史图；
  - `g_last_generated`/`g_last_received` 兜底改为**仅限图生图意图入口**生效：`/img2img` 指令、`comfyui_img2img` 工具、`comfyui_draw`（当 `want_img2img`）且 `init_images` 为空时。
  - 纯文生图（`/画`、`/draw`、Agent 文生图）从此不再受历史图污染。

## v1.1.6

- **图生图贯彻「大模型不读图」原则**：图生图的参考图是直接作为像素喂给 ComfyUI 的 LoadImage 节点的，大模型不需要、也不应该去"理解/描述"参考图内容；它只负责把用户的变换意图翻译成英文 prompt。因此当 `image` 参数（LLM 传入的参考图 URL）已成功取到图时，`comfyui_img2img` / `comfyui_draw` 的图生图分支**不再去 event / last_event 做无谓的兜底探测、也不再混入 `g_last_generated`（本插件历史生成图）**，避免把用户上几次生成的旧图一起塞进重绘造成结果污染（此前日志出现「注入 3 张参考图」即源于此）。同时在工具 docstring 中明确告知模型：不要浪费步骤调用视觉转述/读取图片内容。

## v1.1.4

- **修复图生图取不到引用图片（平台临时图被清理）**：Agent 做图生图时常传入平台压缩后的临时图路径（如 `/AstrBot/data/temp/compressed_xxx.jpg`），但工具执行时该临时文件已被平台清理删除，导致取图失败、提示"请先发送参考图"。
  - 新增「本插件最近生成的图」兜底（`g_last_generated`）：本插件每次生图成功都记录真实大图路径，引用本插件生成的图做图生图时直接回退到真实路径。
  - 新增「会话最近收到的图」兜底（`g_last_received`）：在 LLM 工具调用前（`_capture_llm_event`）趁图片尚未被剥离/清理时提前缓存用户发来的图路径，引用自己发的图做图生图时回退使用。
  - `comfyui_draw` / `comfyui_img2img` 在事件与参数均未取到图时，依次回退 `g_last_generated` → `g_last_received`。

## v1.1.3

- **根治与伴侣插件共存时的重复发图**：`comfyui_draw` / `comfyui_img2img` 工具不再在工具内部调用 `event.send` 自发生图。改为统一返回结果，由调用方（或 AstrBot 框架）负责发送：
  - 伴侣插件通过 proactive 管道调用（带 `source: "我会永远陪着你"`）时，返回 `{"image_path": ...}` JSON 文本，由伴侣插件解析并自行发图；
  - 原生对话或伴侣 Agent 自主 tool_call（不带 source）时，直接返回图片节点，由框架渲染给用户。
  这样无论哪种调用方，生图只走本插件一次、发图只由调用方完成，彻底消除重复出图。

## v1.1.2

- **新增 `enable_llm_tools` 配置开关**：关闭后 LLM 对话不再自动调用画图工具，仅支持指令画图，避免与伴侣插件等第三方插件共存时双重大模型触发导致重复出图。

- **修复 `enable_llm_tools` 开关误伤伴侣插件**：关闭开关后，伴侣插件等第三方通过 tool_call 主动调用（带 `source` 标记）不再被拦截。

## v1.1.1

- **修复 `llm_img2img`（图生图工具）重复发送图片**：此前只有 `llm_draw`（文生图）在伴侣插件调用时跳过 `event.send` 避免重复发图，但 `llm_img2img` 函数签名缺少 `source` 参数且发图处没有拦截逻辑，导致伴侣插件调用图生图时图片被重复发送。现对齐两个工具的行为：`llm_img2img` 新增 `source` 参数，发图前同样判断是否为伴侣插件调用，若是则跳过 `event.send`，由伴侣插件负责发图。

## v1.0.73

- **新增 denoise（降噪幅度/重绘强度）支持**：图生图时控制输出偏离原图的程度。
  - **工作流配置**：新增 `default_denoise` 字段（0~1，默认 -1 表示不注入/沿用工作流原始值）。
  - **指令参数**：`/draw`、`/img2img`、`/画xxx` 均支持 `--denoise 0.7`。
  - **LLM 工具**：`comfyui_draw` 和 `comfyui_img2img` 均新增 `denoise` 参数，大模型可根据用户意图自动调整：说"微调"用低值（0.4~0.6），说"大改/风格转换"用高值（0.7~0.9）。
  - **实现**：`workflow_builder.set_denoise` 遍历所有采样器节点注入 denoise 值。

## v1.0.72

- **修复引用图片（Reply）取不到的致命 Bug**：`_extract_images` 用 `isinstance(comp, Reply)` 判断 Reply 组件，但生产环境中 `from astrbot.api.message_components import Reply` 可能导入失败（`Reply = None`），导致即便日志显示 `ComponentType.Reply` 且有内嵌 Image，也永远进不了 Reply 分支。改为用 `comp.type` 属性（字符串 `"Reply"`）判断，不依赖类引用。
  - 同时修复了 `Image` 和 `CardImage` 的同类隐患：`isinstance` 失败时以 `comp.type` 兜底。
- **`llm_img2img` 工具补齐 `image` / `img2img_workflow` 参数**：此前只给 `comfyui_draw` 加了这两个参数，`comfyui_img2img` 漏了，导致 LLM 传 `image` 时直接报 `unexpected keyword argument`。现在两个工具的接口一致，LLM 调哪个都能正常工作。

## v1.0.71

- **修复 `/drawhelp` 文本中的中文弯引号导致加载报错**：字符串内嵌的 `"` `"` 被解析器误识别为 Python 定界符，改为单引号包裹。

## v1.0.70

- **LLM 工具 `comfyui_draw` 全面支持图生图**：新增 `image` 参数（参考图 URL）和 `img2img_workflow` 参数（图生图专用工作流名）。LLM 调用时传入 `image` 即可触发图生图模式，无需切换 `comfyui_img2img` 工具。图片来源同时支持：`image` 参数 URL 下载、事件自动提取（消息附带/引用回复图片）、兜底原始事件回退，三者合并并自动去重。
  - 工作流选择优先级：`image` + `img2img_workflow` 双指定 → 走对应图生图工作流；只传 `image` → 语义匹配 `workflow` 参数，未指定则走图生图默认工作流；不传 `image` → 纯文生图。
- **分离默认工作流**：新增配置项 `default_img2img_workflow`，图生图时独立指定默认工作流。文生图仍用 `default_workflow`。所有绘图入口（`/draw`、`/img2img`、`/画xxx`、`llm_draw`、`llm_img2img`）均正确传递 `is_img2img` 标志。
- **工作流名匹配增强**：`_resolve_workflow` 新增按文件名（`workflow_name`）回退匹配，支持精确文件名、带/不带 `.json` 后缀三种情况。解决 LLM 把工作流文件名（如 `sd.json`）误当工作流名称（如 `默认` 或 `真人图`）传入的问题。LLM 工具描述也增加了提示说明。
- **`/workflows` 命令增强**：新增 `set_img2img 名称` 子命令，可在聊天窗口设置图生图默认工作流；列表视图同时显示文生图/图生图两个默认标记。
- **修复 `_resolve_workflow` 错误信息**：工作流未配置时的报错文案从「未配置任何 ComfyUI 服务器」修正为「未配置任何工作流」。

## v1.0.69

- **修复 ComfyUI 提交 prompt 返回 400 错误**：图生图注入 LoadImage 节点时，错误地把图片引用设为 `[name, subfolder, type]` 列表格式——这是 ComfyUI 节点连线的内部引用格式，不是 LoadImage `image` 输入的正确值。LoadImage 的 `image` 输入应为**字符串（文件名）**。列表格式导致 ComfyUI 在验证工作流时拒绝接受（400 Bad Request）。改为直接传入 `upload_image` 返回的 `name` 字符串。

## v1.0.68

- **修复取图永远为空的致命 Bug**：`_extract_images` 一直用 `getattr(event, "message_components", None)` 来读消息组件链，但 `message_components` **不是** `AstrMessageEvent` 的属性（正确属性是 `event.get_messages()` 返回的 `message_obj.message`），导致 `comps` 永远是空列表 `[]`，无论用户发的是直接图片、引用图片还是卡片图片，取图都返回空。改为 `event.get_messages()` 后，aiocqhttp 适配器正确解析的 `Image`/`Reply` 组件链会被正确读到。

## v1.0.67

- **修复「画真人图 + 引用图片」不触发图生图**：根因是 `画` 系指令（`cmd_draw_wf`，正则 `^[/／]?画\S*`）与 `/draw` 指令调用 `_do_draw` 时根本没传 `init_images`，只有 `/img2img` 才会取图，导致用户用「画真人图 + 引用图片」这种自然语言方式时被当作文生图直接画出、参考图节点丝毫未改。
  - 现在 `cmd_draw_wf` 与 `/draw` 也会在绘图前调用 `_extract_images(event)`：若消息或引用(回复)里带了图片，则自动按图生图处理（参考图注入 LoadImage 节点）；无图则照旧文生图。无需用户强写 `/img2img`。
  - 因此「画真人图 + 引用图片」「/draw 猫 + 图片」等组合现在都能正常图生图，且全程带 `[取图]` 诊断日志（此前这类路径连 `[取图]` 日志都不会出现，正是排查盲区）。

## v1.0.66

- **修复图生图「图片没传上去 / 参考图节点仍是原值」**：根因是 `_extract_images` 返回空，`if init_images:` 分支整段被跳过（既不上传也不注入）。加固点：
  - 新增 `on_using_llm_tool` 钩子，在 LLM 工具调用前捕获**完整原始事件**（图片组件尚在），并由 `comfyui_img2img` 在「工具 event 取不到图」时回退到该原始事件再取一次，解决「工具被调用时 event 里的图片已被 LLM 消费/剥离」的常见坑。
  - `_image_to_local_path` 解析后新增 `os.path.exists` 校验：平台只给「裸文件名」而非本地路径时不再误当成本地文件上传，并明确打日志。
  - 取不到任何图时，把每个消息组件的 `repr` 打进日志，便于区分「event 里压根没图」还是「图解析失败（url/file/path 值是什么）」。
  - 说明：注入只在提交给 ComfyUI 的内存 `prompt` 里做，不会修改磁盘上的工作流 `.json` 文件，因此查看原文件看到「节点还是原来的」是正常现象。

## v1.0.65

- **图生图取图改为多来源 + 详细日志**：`_extract_images` 现在支持从多种渠道获取参考图，不再是单一的「消息内直接附带图片」。
  - 来源覆盖：① 消息中直接附带的图片（含「文字 + 图片」混合、`/img2img 描述 + 图片`）；② 引用/回复消息里的图片（先读 `Reply.chain` 内嵌的 `Image`，若引用只含占位符再用 AstrBot 内置 `quoted_message_parser.extract_quoted_message_images(event)` 按 `reply.id` 走平台 API 回退拉原图）；③ 卡片图片 `CardImage`。
  - 单张图 `convert_to_file_path` 失败或无 `url`/`file` 时，回退到 `path` 字段；兼容 `data:image/...;base64,` 形式并剥离 `file:///` 前缀；多来源自动去重。
  - 取图全程打日志：打印消息组件清单、引用消息 id 与链内组件数、每张图的成功来源与本地路径、失败时的 `url/file/path` 实际值，以及最终取得数量；取不到任何图时明确提示，便于排查「发了图却说没收到」的问题。该内置 API 在旧版本缺失时自动降级为空，不影响主流程。

## v1.0.62

- **`comfyui_draw` 新增 `source` 来源参数，支持伴侣插件专属格式化**：`source` 命中「我会永远陪着你」时，对传入的整段提示词启用专属处理（`_format_companion_prompt`）——按 `Negative prompt:` 拆分正/负向后，正向只抽取「用户原始诉求(user request)」与「构图连续性([Composition and continuity])」两块标准内容，负向保留标签并去除 `Do not ...` 元指令，同时过滤掉时间/日程/位置/情绪等无关事实、分节标题、`[section compacted]` 与 `dup` 等截断占位符；其它来源或留空仍走通用拆分清洗(`_split_external_prompt`)。
  - 伴侣插件侧需在「自定义生图工具额外参数(extra_params)」配置 `{"source": "我会永远陪着你"}` 即可触发。

## v1.0.61

- **修复伴侣插件传入提示词「正向/负向混在一起 + 含无效标记」**：`astrbot_plugin_private_companion` 的 tool_call 生图会把整段（含 `Positive prompt:` / `Negative prompt:` 段落、`[section compacted]` 占位符、`[User image request]` 等分节方括号标题）塞进单个 `prompt` 参数。原逻辑把它整体当正向、负向留空，导致负向内容（如 `cropped head, nsfw ...`）混入正向、且方括号被当成 prompt-editing 语法扰乱生成。
  - 新增 `_split_external_prompt`：按 `Negative prompt:` 拆分正/负，去掉 `Positive prompt:` 标签，清除 `[section compacted]` 与含空格的方括号分节标题，并压缩空白。
  - `llm_draw` 现先拆分清洗再分别传入 `_do_draw` 的正/负向（负向优先用拆分出的，否则回退到 `negative_prompt` 参数）。未含 `Negative prompt:` 标记的普通提示词原样透传，不影响 `/draw` 与常规 AI 对话。

## v1.0.60

- **修复 `comfyui_draw` 被 `astrbot_plugin_private_companion` 解析不到图片**：伴侣插件的生图后端（tool_call）会 `await` 调用本工具，并把返回值 `str(result)` 解析为图片路径或图片数据（优先按 JSON 找 `image_path`/`path` 等键，否则正则匹配路径/URL/base64）。此前工具 `return` 的是俏皮文本，故解析失败。
  - `_do_draw` 现以 `(图片节点, 本地绝对路径)` 元组产出；`/draw` 与「画」系指令解包后只 `yield` 节点，行为不变。
  - `llm_draw` 取出本地路径，以 `json.dumps({"image_path": <绝对路径>, "status": "ok"})` 返回，显式带 `image_path` 键供伴侣插件按 JSON 解析为图片（直接返回 Windows 路径字符串会被正则只截到文件名，解析失败，故用 JSON）。
  - 伴侣插件传入的是合成事件（无真实平台），`llm_draw` 内的 `event.send` 会失败，现已忽略该异常，图片仍通过 `return` 交回给它解析；原生对话里图片照常 `event.send` 展示，工具结果文本交给 LLM。

## v1.0.59

- **修复 `comfyui_draw` LLM 工具被第三方插件 `astrbot_plugin_private_companion` 主动生图时崩溃**：原工具是异步生成器（`async def ... yield`），伴侣插件用 `await handler(...)` 调用会报 `object async_generator can't be used in 'await' expression`。现改为普通协程，遍历 `_do_draw` 产出的图片节点并主动 `event.send` 发出，两种调用方（AstrBot 原生工具管线 / 第三方 `await`）均兼容。文本类提示本就由 `_do_draw` 经 `_send` 直发，不受影响。
- **打包改进**：`build_zip.ps1` 产物文件名带版本号（如 `astrbot_plugin_comfyui_anima_v1.0.59.zip`）并统一放入 `dist/` 目录，不再覆盖历史已打的包，便于归档回滚。

## v1.0.58

- 移除「画」系指令（`cmd_draw_wf`）的临时诊断日志（`logger.info("[cmd_draw_wf] 收到消息...")`）。功能与 v1.0.57 完全一致，仅清理调试输出。

## v1.0.57

- **修复「画」系指令无法识别（如 `/画真人`）**：原 `@filter.regex(r"^[/／]画\S*")` 强制要求前导斜杠，而 AstrBot 的 regex 过滤器匹配的是去除前导 `/` 后的文本，导致 `/画真人` 匹配不到。改为斜杠可选 `^[/／]?画\S*`，并在解析时 `lstrip` 统一触发词，无论是否带 `/` 都能正确提取工作流名。

## v1.0.56

- **新增「画」系中文绘图指令（新增指令，非 `/draw` 别名）**：
  - `/画<工作流名> 提示词` 用指定工作流作画，如 `/画真人 一个女孩`；
  - `/画` `/绘图` `/绘画` `/画图` `/画画` + 提示词 用默认工作流，如 `/绘图 一个女孩`；
  - 找不到指定工作流时俏皮提示并退回默认工作流；只写触发词没给提示词时撒娇提醒。
  - 与 `/draw` 并存、互不冲突，并复用其参数解析（`--lora`/`--w`/`--h`/`--seed` 等，`--wf` 优先级最高）。
  - `/drawhelp` 已补充分类说明。

## v1.0.55

- **文档/注释修正：预设分隔符统一为 `/`（非 `-`）**。正确语法是 `--名称/预设名`（如 `--安魂曲/预设1`），代码 `_parse_draw_args` 自 v1.0.48 起即用 `/` 分隔（以免和 LoRA 名字里常见的 `-` 冲突）。此前 v1.0.54 在 README、`_conf_schema.json` hint、`/help` 文本与代码注释里误写成 `--名称-预设名`/`-`，本次全部改为 `/`，与代码实际行为一致。

## v1.0.54

- **文档补全：常驻预设 `0` 功能说明**。v1.0.52 新增的「名为 `0` 的预设每次都自动带上」之前只在代码与变更日志里，用户无感知。本次：
  - `_conf_schema.json` 的 `presets` 字段 hint 增加该说明（配置界面即可看到）；
  - `README.md` 的「LoRA 库字段」与「指令」两处补充 `--名称/预设名` 用法及常驻预设 `0` 的解释。

## v1.0.53

- **移除「🎨 本次启用 LoRA」回显消息**：出图时不再向用户发送「本次启用 LoRA」的提示消息。启用信息仍完整记录到后台日志（`[LoRA] 启用 名称 → 文件名`），便于排查，但不再打扰用户。

## v1.0.52

- **新增「常驻预设」：名为 `0` 的预设每次都带上**。LoRA 预设里若配置了名字为 `0` 的预设（如 `[0|...]`），则该 LoRA 被启用时，无论用户是否用别的预设（`--名称/预设名`）甚至完全不带预设，这个 `0` 预设的提示词都会自动追加。已显式指定 `--名称/0` 时不会重复追加。
  - 实现：在 `active_map` 算定后，收集所有被启用 LoRA 中名为 `0` 的预设，调用既有 `_apply_lora_presets` 追加，并重新写入正向提示词节点（因提示词在更早位置已写过一次）。
  - 已用等价实现复现验证三种场景：纯 `--安魂曲`（带 0）、`--安魂曲/1`（1 与 0 都带）、`--安魂曲/0`（0 仅一次）。

## v1.0.51

- **配置文案修正**：全局「LoRA 库」里的 `model_name` 字段，显示名称由「ComfyUI 文件名（别名）」改为「模型文件名」，提示文案同步说明「/draw --名称 就是按这个名字去 ComfyUI 加载对应的 LoRA 文件」。字段代码 key 不变（仍是 `model_name`，避免破坏兼容）；仅改配置界面显示与说明，不影响功能。

## v1.0.50

- **修复 `--名称` 临时启用 LoRA 时「节点: 无 / 最终启用: 无」（核心根因修复）**：
  - 根因：`apply_loras` 只遍历「工作流配置的 `loras_config`」来注入/改写的 LoRA。若工作流没在 `loras_text` 里引用该 LoRA（即 `loras_config` 为空），即便用户 `--安魂曲` 请求了，循环也不执行，节点永远加不进去。之前看起来「`--安魂曲/1` 正常」只是预设文本让图变了样，节点其实同样没加（两种命令日志都是 `LoraLoader 节点: 无`）。
  - 修复：在调用 `apply_loras` 前，若 `--名称` 请求的 LoRA 不在工作流的 `loras_config` 里，则自动从**全局 LoRA 库**补全完整配置（含真实 `model_name`、权重、`model_only`），使 `apply_loras` 能据此新建节点。这样纯 `--安魂曲`（不带预设）即可直接启用，无需在工作流里预先引用。
  - 已用真实模块复现验证：工作流无 LoraLoader 节点、`loras_config` 仅含「安魂曲」一项时，`apply_loras` 成功新建 `LoraLoaderModelOnly` 节点并正确接入底模链路（`lora_name=anhunqu.safetensors`、`strength_model=1.0`）。
  - 兜底提示：若 `--名称` 请求的 LoRA 在全局库也找不到，会明确告警「请先在全局 LoRA 库配置并填好 model_name」。
  - 注意：注入新节点依赖底模锚点探测（优先 CheckpointLoader 类节点），标准 Anima 工作流一般可自动探测到；若探测失败日志会提示在工作流配置填 `lora_anchor`。

## v1.0.49

- **`/draw` 增加「本次启用 LoRA」回显**：跑完会直接告诉你启用了哪些 LoRA、加载了哪个 `.safetensors` 文件（未配置 `model_name` 时明确告警「节点沿用工作流默认文件，可能不是该 LoRA」）。这样纯 `--名称`（不带预设）是否真的生效一目了然，不再只能靠看图猜。
- **排查结论（重要）**：经真实模块复现验证，`--安魂曲` 与 `--安魂曲/预设` 对 LoRA 节点的处理**完全对称**——两者产出的启用请求都是 `{安魂曲: None}`，差异仅在于 `/预设` 会额外往提示词追加预设文本。`--名称/预设` **只改提示词、不改变 LoRA 文件加载**；文件由配置 `model_name` 决定，与是否带预设无关。若你觉得「纯 `--安魂曲` 没加上、带预设却正常」，多半是 `model_name` 没填：节点会沿用工作流默认文件（两种命令都一样），而带预设时因为提示词变了图「看起来像加了」。请检查 安魂曲 这一项的 `model_name` 是否填了真实文件名。

## v1.0.48

- **进一步增强 `--名称` 简写对「带版本/后缀 LoRA 名字」的匹配（更健壮）**：
  - v1.0.46 仅用 `名称-` / `名称_` 前缀匹配，仍漏掉 `安魂曲1`、`安魂曲_v1`、`安魂曲 v1`、`安魂曲V1` 这类没有 `-`/`_` 分隔、或用了别的后缀的写法。
  - 新增 `_lora_name_matches` / `_normalize_lora_name`：匹配支持「精确 / 对称前缀（带 `- _ 空格 （ ( 【 [` 分隔，命令短名与配置全名双向互通）/ 去掉末尾版本号后缀后相等」三种方式。`/draw 1girl --安魂曲` 现在能命中配置名为 `安魂曲-1`、`安魂曲1`、`安魂曲_v1`、`安魂曲 v1`、`安魂曲V1`、`安魂曲` 等任意写法；反向（`--安魂曲-1` 命中配置短名 `安魂曲`）也成立。
  - 已用真实模块复现脚本验证上述全部写法均正确改写对应 LoraLoader 节点。
- **未填真实文件名时给出明确告警**：LoRA 已启用但配置 `model_name` 为空时，节点只会改权重、文件名仍保留工作流默认值。现通过 `on_warning` 回调明确提示，便于排查「看着没加上 / 出的不是这个 LoRA」的问题（多半是漏填 model_name）。

## v1.0.46

- **修复 `--名称` 简写无法启用「名字含 `-` 后缀」的 LoRA（如 `安魂曲-1`）**：
  - 根因：v1.0.41 引入 `--名称-预设名` 时把第一个 `-` 当成了「名称-预设」分隔符，导致名字里本就含 `-` 的 LoRA（很多 LoRA 文件名带 `-1`/`-v2` 之类）被错误撕开，命令解析出的 key 与工作流配置的名字对不上，于是 `--安魂曲` 匹配不到 `安魂曲-1`。
  - 预设分隔符由 `-` 改为 `/`：`--安魂曲/预设1` 引用预设，名字里的 `-` 不再被误撕（如 `--安魂曲-1` 现在是完整名字 `安魂曲-1`）。
  - `apply_loras` 增加**前缀匹配**：命令简写 `安魂曲` 也能启用工作流里名为 `安魂曲-1`、`安魂曲_v2` 这类带版本/后缀的 LoRA（精确优先，未命中再按 `名称-`/`名称_` 前缀匹配），所以 `/draw 1girl --安魂曲` 现在就能加上对应 LoRA 了。

## v1.0.45

- **报错提示不再直接把原始异常抛给用户**：真实错误（含堆栈）只写进日志，用户看到的是经过包装的可爱萌系提示。
  - 新增 `_classify_error`（按异常类型粗分为 连接失败 / 超时 / 服务器错误 / 其它）、`_friendly_error`（记日志 + 取话术）与话术池 `_ERR_HINTS`（每类多条随机，避免千篇一律）。
  - 覆盖 `_do_draw` 全部对外报错点：提交任务失败、服务器无任务 ID、出图超时、未找到输出图片、下载图片失败、工作流加载失败；以及 `/loraon`/`/loraoff` 的保存异常。
  - 例：ComfyUI 连不上时，用户看到的是「呜…绘图服务器好像联系不上了呢，可能它正在打盹，麻烦联系管理员看看吧～」之类，而不是 `Cannot connect to host ...`。
  - 配置类问题（未配置服务器/工作流等）保留可读原因，但用可爱口吻包裹并提示联系管理员。

## v1.0.44

- **修复 `/draw` 指令解包参数个数不匹配导致的崩溃**：`_parse_draw_args` 自 v1.0.41 起返回 7 元组（含 `lora_presets`），但 `cmd_draw` 的解包仍按 6 个写，导致任意 `/draw` 调用都直接抛 `ValueError: too many values to unpack (expected 6)`。现已补上 `lora_presets`，并把解析出的预设正确传给 `_do_draw`（如 `/draw 1girl --鉴定师-1`）。

## v1.0.43

- **LoRA 预设提示词改为单个文本框（textarea）**，不再用嵌套的对象数组。
  - 配置格式：``[预设名|提示词] [名字2|提示词, solo, 1girl]``——每套预设用 `[名称|提示词]` 表示，多套之间用空格隔开；提示词里可以包含逗号（中英文均可，不会因逗号被拆散）。
  - 好处：直接粘贴一串标签即可，不用在多个子字段里逐个填；`_conf_schema.json` 的 `presets` 由 `template_list` 改为 `text`。
  - 预设提示词统一追加到**正向**提示词（`/`draw 提示词 --名称-预设名`）；旧的「正向/负向」双字段格式已不再支持，但解析器对旧版对象数组做了兼容兜底，升级不会直接崩。
  - 新增 `_parse_presets` 解析器（字符串按 `[...]` 切块、块内首个 `|` 分隔名称与提示词），`_loras_of` 与 `_apply_lora_presets` 均走它，并用 `--安魂曲-预设1` 按名称命中。

## v1.0.42

- **移除工作流级的「仅模型」配置项（`lora_model_only`）**。
  - 原因：自 v1.0.41 起，每个 LoRA 是否「仅模型」已在全局 LoRA 库里逐 LoRA 配置（`model_only`），工作流级那个只是「几乎永远用不到的兜底默认值」，属于冗余。现在统一由全局库决定，工作流配置更简洁。
  - 行为不变：装配 LoRA 时一律优先用该 LoRA 在全局库里的 `model_only`（库里没有的 LoRA 默认按「仅模型」处理）。`lora_clip` 的提示文案也同步改为引用全局库里的开关。
  - `_conf_schema.json` 删除了工作流模板里的 `lora_model_only` 字段；`main.py` 不再读取它，回退值固定为「仅模型」(`True`)。

## v1.0.41

- **LoRA 配置大重构：抽出「全局 LoRA 库」+「工作流默认启用列表」**。
  - 新增顶层 `loras` 配置（数组对象，类似工作流列表），每个 LoRA 含：`name`(引用名)、`model_name`(ComfyUI 文件名)、`model_only`(是否仅模型，可逐 LoRA 配置)、`weight`(默认权重)、`keywords`(触发词)、`presets`(多套提示词预设，每套含 `name/positive/negative`)。不再用 `|` 拼字段，配置更直观。
  - 工作流里的 `loras_text` 简化为 `名称|权重|是否启用` 三字段，仅作「本工作流默认启用/权重」；真正文件名、是否仅模型、预设提示词都去全局库里按名称查。留空则本工作流不默认启用任何 LoRA（仍可用 `/draw --名称` 临时启用）。即使写了、标记为禁用也不生效。
  - 组装时按名称把「工作流默认」与「全局库」合并成完整配置；库里找不到的名称仅用工作流里的有限信息（文件名缺失，注入时告警）。
- **LoRA 预设提示词**：`/draw 1girl --安魂曲-预设1` 表示用「安魂曲」的「预设1」预设，把其 positive/negative 追加进工作流的正/负向提示词。预设不存在时记录告警并跳过、不影响出图。
- **逐 LoRA 独立 `model_only`**：每个 LoRA 可单独决定用「仅模型」(LoraLoaderModelOnly) 还是完整 (LoraLoader) 注入；工作流的 `lora_model_only` 作为缺省回退。
- **修复多 LoRA 链式接线 / 全模型模式 bug**：旧版多个注入节点都直接接主模、中间节点输出被丢弃（仅最后一个生效）；新版改为正确链式串联（第 n 个接第 n-1 个输出），并把 clip 路改接到链末端最后一个完整 LoraLoader。同时修复了当 `model_src==clip_src`（如 CheckpointLoader 同时出 model 与 clip）时，clip 消费节点误把 KSampler 也算入、导致其 `model` 被错写成 slot1 的问题（旧版全模型模式即存在，因默认仅模型未暴露）。
- `/loraon`/`/loraoff` 改为直接操作工作流 `loras_text`；若目标 LoRA 不在默认列表但存在于全局库，会自动追加一条默认启用/禁用项。`/loralist` 现展示「仅模型/模型+CLIP」与预设名。`/drawhelp` 同步说明预设语法。
- `tests/test_logic.py` 的 1c/1d 断言已同步为 `model_only` 默认 True 的行为。
- **文档与打包完善**：
  - `README.md` 新增「LoRA 的启用 / 禁用 / 注入」章节，说明启用改写、真禁用（删节点重连）、按配置注入与未覆盖节点保持原样的行为，便于用户理解「为什么配置里开了 LoRA 工作流里却看不到 / 禁用了仍报错」等常见疑问。
  - `build_zip.ps1` 打包文件清单加入 `CHANGELOG.md`，使发布包自带更新日志。

## v1.0.40

- **`/draw` 指令新增 LoRA 简写语法**：
  - `--安魂曲` 等价于 `--lora 安魂曲:1`（权重默认 1.0）。
  - `--安魂曲:0.5` 等价于 `--lora 安魂曲:0.5`。
  - 名称与权重之间的冒号同时支持半角 `:` 与全角 `：`（已做归一）。
  - 解析方式由正则改为 token 化遍历：先处理已知取值型参数（`--lora`/`--wf`/`--w`/`--h`/`--seed`，会吃掉其后一个值 token），其余未知 `--xxx` 一律视为 LoRA 简写，因此 `--wf sd` 等不会误判成 LoRA。旧写法 `--lora 名称[:权重]` 完全兼容。
  - 同步更新了 `cmd_draw` 文档串与 `/drawhelp` 帮助文本。

## v1.0.39

- **修复 `/draw --lora 名称:权重` 解析丢失中文名（只取首字）的 bug**：
  - 根因：原正则 `--lora\s+(\S+?(?::\d+(?:\.\d+)?)?)` 中 `\S+?` 非贪婪、后接可选组 `(?::\d+...)?`，正则引擎在只吃下第一个汉字（如「安」）后，因后续字符非冒号、可选组匹配空即停止回溯，于是 `--lora 安魂曲:1` 被解析成 `{'安': None}`，与配置里的「安魂曲」匹配不上，导致命令行指定的 LoRA 静默不加载（即使配置里禁用、命令行想强制启用也失效）。
  - 修复：改为贪婪捕获整个 token `--lora\s+(\S+)`，权重交给已有的 `token.split(":", 1)` 处理（`安魂曲:1` → name=`安魂曲`、weight=`1`；`安魂曲` → name=`安魂曲`）。

## v1.0.38

- **修复完整模式（`lora_model_only=false`）注入时崩溃**：`clip_consumers` 在上一版改为 `(node, field, slot)` 三元组，但重接 clip 路的循环仍按二元组解包，触发 `ValueError: too many values to unpack (expected 2)`。现已修正为该循环解包三个变量（第三个为实际 slot，循环内未使用）。

## v1.0.37

- **修复完整模式（lora_model_only=false）下 LoRA 的 CLIP 没接上的问题**：
  - 根因 1：锚点探测里 clip 源判定被限制为 `val[1] == 1`，而 CLIPLoader 等节点的 CLIP 输出在 **slot0**，导致 `clip_src` 探测不到、`clip_consumers` 为空，正向/负向提示词都接不上。现已去掉 slot 限制，按实际引用探测。
  - 根因 2：注入的 `LoraLoader` 其 `clip` 输入被硬编码为 `[clip_src, 1]`，对 CLIPLoader（CLIP 在 slot0）是错的。现改为**从编码器实际引用 clip 源的 slot 推导**，兼容 CheckpointLoader(slot1) 与 CLIPLoader(slot0)。
  - 新增诊断日志：注入前打印 `模式/model源/clip源`，注入时打印 `clip消费节点` 清单，便于真机核对。

## v1.0.36

- **修复配置项显示问题**：
  - `lora_model_only` 的 `type` 从 `boolean` 改为 `bool`（AstrBot 仅认 `bool` 渲染成开关，原先被退化成输入框）。现在它是一个正常的 switch 开关。
  - `lora_anchor` 显示名改为「**主模节点 ID**」（更直观）；提示里把示例数字（如 4）明确标注为「仅举例、非默认值」，避免被误读成默认值。
  - `lora_clip` 同步改用「主模 CLIP 节点 ID」口径，与上方主模节点保持一致。

## v1.0.35

- **新增 `lora_clip` 配置项（工作流级，可选）**：显式指定 CLIP 模型节点 ID（如 CLIPLoader / CheckpointLoader 的 CLIP 一侧）。
  - 与已有的 `lora_anchor`（model 源）分离，可分别指定 model 源与 clip 源，兼容「正向 / 负向提示词用不同 CLIPLoader」等分离式工作流，也用于在完整模式（lora_model_only=false）下自动探测失败或接错 clip 源时手动兜底。
  - 仅模型模式（默认）不需要此项；填了也会被忽略。

## v1.0.34

- **LoRA 注入改用「加载LoRA（仅模型）」节点（LoraLoaderModelOnly）**。此前在没有现成 `LoraLoader` 节点、需要自动注入时，插件会新建完整的 `LoraLoader`（同时接 model 与 clip 两条路），要求工作流既能探测到 model 锚点、又能探测到 clip 锚点。若工作流没有 clip 源（如未配置 `lora_anchor`、或 CLIP 路结构特殊），注入就会失败、LoRA 被静默跳过。
  - 现在注入默认使用 `LoraLoaderModelOnly`：**只把 LoRA 叠加到去噪网络（MODEL），只需 model 锚点即可**，不再要求 clip 锚点，兼容性最好。
  - 新增配置项 `lora_model_only`（工作流级，默认 `true`）：关闭后退回完整 `LoraLoader`（同时影响 model + clip），适用于需要文本编码器权重的 LoRA（此时仍需工作流能探测到 model + clip 两个锚点）。
  - 注入日志现在会标注「（仅模型）」或「（模型+CLIP）」，便于核对。

## v1.0.33

- **LoRA 注入失败告警升级为「可操作诊断」**。此前当工作流既没有 `LoraLoader` 节点、又没有配置 `lora_anchor`（底模加载节点）时，插件只会打一行模糊 warning 然后静默跳过 LoRA（即用户反映的「设置里开了 LoRA，但最终工作流里看不到」）。现在该告警会：
  - 明确指出本次被跳过的 LoRA 名称；
  - 给出两种解决办法（填 `lora_anchor` / 在工作流里加 `LoraLoader` 节点）；
  - **直接列出当前工作流所有节点的「键名 + class_type」**，用户照着把对应键名（如 CheckpointLoader 的键名）抄进工作流配置的 `lora_anchor` 即可，无需再猜。

## v1.0.32

- **新增：LoRA 决策全过程日志**，用于排查「设置里开了 LoRA，但最终工作流里看不到」。现在每次绘图会依次打印：
  - `LoRA 配置解析`：`loras_text` 解析出的每个 LoRA（名称/别名(文件名)/权重/enabled/load_node）；
  - `LoRA active_map`：本次实际请求启用的 LoRA 集合；
  - `[LoRA] ...`：工作流现有 `LoraLoader` 节点、以及每个 LoRA 被判定为「改写已有节点 N / 待注入 / 禁用删除 / 跳过」的结果，注入完成后打印新建节点 ID 与锚点来源，最终打印实际启用列表。
- **提示**：当 LoRA 未填「别名(文件名)」且被分配到已有 `LoraLoader` 节点时，日志会明确警告「仅改权重、未改文件名」——这是常见的“看起来没生效”的原因之一。

## v1.0.31

- **修复：工作流无 LoRA 节点时注入锚点探测过窄**。旧逻辑只在 `class_type` 含 `checkpointloader` 的节点里找注入锚点，若工作流用 `UNETLoader`+`CLIPLoader`、或自定义底模节点（类名不含 checkpointloader），开启的 LoRA 会被**静默丢弃**。现在改为与节点类名无关的探测：从采样器的 `model` 输入、CLIP 文本编码的 `clip` 输入反推上游，兼容 `UNETLoader+CLIPLoader` 分离式工作流（model 与 clip 可来自不同上游节点）。
- **新增：注入失败显式告警**。配置了启用 LoRA、但工作流无 LoRA 节点且探测不到任何锚点时，通过 `on_warning` 回调打印告警（提示去配 `lora_anchor` 或检查底模节点），不再无声吞掉配置。

## v1.0.30

- **调试日志**：`_do_draw` 在把工作流提交给 ComfyUI 之前，会用 `logger.info` 打印最终拼接完成的工作流 JSON（含提示词、宽高、LoRA 注入/禁用后的节点、种子）。便于核对「配置组装的工作流是否正常」，日志搜索关键字 `最终工作流（提交给 ComfyUI）` 即可定位。

## v1.0.29

- **LoRA 真禁用**：禁用某个 LoRA 时，不再只是把 `strength_model`/`strength_clip` 置 0，而是把对应的 `LoraLoader` 节点从工作流图中**删除**并接通其上下游（model/clip）。彻底避免「权重 0 但仍加载文件、文件缺失即报错、占用显存」的问题；支持链式 LoRA（A→B→C）的穿透重连。
- **LoRA 按配置注入**：工作流本身没有 `LoraLoader` 节点时，可在工作流配置中填写 `lora_anchor`（底模 `CheckpointLoader` 节点的键名，如 `4`；留空则自动探测 `CheckpointLoader`），插件会在锚点之后链式新建 `LoraLoader` 节点并接好线，实现「一份干净工作流 + 不同 LoRA 配置 = 不同出图」。禁用项不会被注入。
- **保留未配置节点**：工作流里存在但未被任何 `loras_text` 配置项覆盖的 `LoraLoader` 节点，保持原样不动。
- **配置项新增**：`_conf_schema.json` 增加 `lora_anchor` 字段。
- **测试**：`tests/test_logic.py` 新增真禁用重连、按配置注入、链式多注入三组用例（纯逻辑测试已通过）。

## v1.0.28

- 初始已发布功能（多服务器、多工作流、LoRA 管理、Anima 标签翻译等）。
