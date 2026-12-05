<template>
  <div class="loras-view">
    <div class="view-head">
      <div>
        <h2>LoRA 库</h2>
        <p>卡片式查看 LoRA：封面图、关键字、底模、触发词、描述；可编辑、上传封面或从 C 站链接抓取。停用的 LoRA 在所有工作流都不会加载（含工作流内置 LoRA）。</p>
      </div>
      <Teleport to="#mobile-filter-slot" :disabled="!isMobile">
        <div class="view-actions">
          <n-button :loading="loading" @click="load">刷新</n-button>
          <n-button :type="selectMode ? 'primary' : 'default'" ghost @click="toggleSelectMode">{{ selectMode ? "退出批量" : "批量管理" }}</n-button>
          <n-button :loading="exporting" @click="exportLoras">导出 JSON</n-button>
          <n-button type="primary" @click="addLora">＋ 新增 LoRA</n-button>
        </div>
      </Teleport>
    </div>

    <div v-if="selectMode" class="batch-bar">
      <n-checkbox
        :checked="allVisibleSelected"
        :indeterminate="someVisibleSelected && !allVisibleSelected"
        @update:checked="toggleSelectAllVisible"
      >全选当前筛选（{{ filteredIndexes.length }}）</n-checkbox>
      <span class="batch-count">已选 {{ selected.size }} 个</span>
      <n-button size="small" :loading="batching" :disabled="!selected.size" @click="batchSetEnabled(true)">批量启用</n-button>
      <n-button size="small" type="warning" :loading="batching" :disabled="!selected.size" @click="batchSetEnabled(false)">批量停用</n-button>
      <span class="batch-hint">停用后：工作流关联项、原话点名、指令与工作台指定都不加载</span>
    </div>

    <Teleport to="#mobile-filter-slot" :disabled="!isMobile">
      <div class="filter-bar">
        <span class="filter-label">底模：</span>
        <n-select
          v-model:value="filterModel"
          size="small"
          style="width: 260px"
          filterable
          :options="baseModelFilterOptions"
        />
      </div>
      <div class="filter-bar">
        <span class="filter-label">分类：</span>
        <n-radio-group v-model:value="filterCategory" size="small" class="filter-radios">
          <n-radio-button value="all">全部 ({{ loras.length }})</n-radio-button>
          <n-radio-button value="角色">角色 ({{ countByCategory("角色") }})</n-radio-button>
          <n-radio-button value="风格">风格 ({{ countByCategory("风格") }})</n-radio-button>
          <n-radio-button value="工具">工具 ({{ countByCategory("工具") }})</n-radio-button>
          <n-radio-button value="__none__">未分类 ({{ countByCategory("__none__") }})</n-radio-button>
        </n-radio-group>
      </div>
      <!-- 关键词搜索：名称 / 关键字 / 分类 / 模型文件名 / 触发词 / 描述；与底模、分类筛选叠加生效 -->
      <div class="filter-bar">
        <span class="filter-label">搜索：</span>
        <n-input
          v-model:value="searchText"
          size="small"
          clearable
          class="filter-search"
          placeholder="搜索名称 / 关键字 / 分类 / 模型文件 / 触发词…"
        />
        <span v-if="searchText.trim()" class="filter-hint">
          匹配 {{ filteredIndexes.length }} / {{ loras.length }} 条
        </span>
      </div>
    </Teleport>
    <div class="lora-scroll">
    <n-spin :show="loading">
      <n-empty v-if="!loading && !loras.length" description="尚未配置任何 LoRA，点「新增 LoRA」添加。" style="padding:60px" />
      <n-empty
        v-else-if="!loading && !filteredIndexes.length"
        :description="searchText.trim() ? `没有匹配「${searchText.trim()}」的 LoRA。` : '当前底模分类下暂无 LoRA。'"
        style="padding:60px"
      />
      <div v-else class="card-grid">
        <div v-for="idx in filteredIndexes" :key="idx" class="lora-card" :class="{ 'is-disabled': loras[idx].enabled === false }">
          <div
            class="card-cover"
            :class="{ 'is-drag': coverDragIdx === idx }"
            @click="openImage(idx)"
            @dragover.prevent="coverDragIdx = idx"
            @dragleave.prevent="coverDragIdx = -1"
            @drop.prevent="onDropCover(idx, $event)"
          >
            <img v-if="loras[idx].image" v-cover-lazy="loras[idx].image" alt="" loading="lazy" />
            <div v-else class="cover-empty">无封面</div>
            <span class="cover-drop-tip">松开设置封面</span>
            <n-checkbox
              v-if="selectMode"
              class="card-check"
              :checked="selected.has(loraKey(loras[idx], idx))"
              @update:checked="(v: boolean) => toggleSelected(loraKey(loras[idx], idx), v)"
              @click.stop
            />
          </div>
          <div class="card-body">
            <div class="card-title">
              {{ loras[idx].name || "(未命名)" }}
              <n-tag v-if="loras[idx].enabled === false" size="tiny" type="warning" :bordered="false">已停用</n-tag>
            </div>
            <div class="card-alias">关键字：{{ aliasFirst(loras[idx].keywords) }}</div>
            <div class="card-meta">
              <n-tag size="tiny" :bordered="false">{{ loras[idx].base_model?.trim() || "通用" }}</n-tag>
              <n-tag v-if="loras[idx].category" size="tiny" type="info" :bordered="false">{{ loras[idx].category }}</n-tag>
              <a v-if="loras[idx].civitai_url" :href="loras[idx].civitai_url" target="_blank" rel="noopener noreferrer" class="civ-link">C站 ↗</a>
            </div>
            <div class="card-actions">
              <n-button size="tiny" @click="showDetail(idx)">详情</n-button>
              <n-button size="tiny" @click="editLora(idx)">编辑</n-button>
              <n-button size="tiny" @click="fetchLora(idx)">抓取</n-button>
              <n-button size="tiny" @click="openCoverEditor(idx)">上传封面</n-button>
              <n-button
                size="tiny"
                :type="loras[idx].enabled === false ? 'success' : 'warning'"
                @click="toggleOne(idx)"
              >{{ loras[idx].enabled === false ? "启用" : "停用" }}</n-button>
              <n-button size="tiny" type="error" @click="removeLora(idx)">删除</n-button>
            </div>
          </div>
        </div>
      </div>
    </n-spin>
    </div>

    <!-- 详情弹窗 -->
    <n-modal v-model:show="detailShow" preset="card" title="LoRA 详情" class="lora-modal narrow" :bordered="false">
      <div v-if="detailItem" class="detail">
        <div class="detail-row"><b>名称：</b>{{ detailItem.name }}</div>
        <div class="detail-row"><b>分类：</b>{{ detailItem.category || "未分类" }}</div>
        <div class="detail-row"><b>底模：</b>{{ detailItem.base_model?.trim() || "通用" }}</div>
        <div class="detail-row"><b>关键字：</b>{{ detailItem.keywords || "—" }}</div>
        <div class="detail-row"><b>模型文件：</b>{{ detailItem.model_name || "—" }}</div>
        <div class="detail-row"><b>触发词：</b><pre>{{ detailItem.trigger_words || "—" }}</pre></div>
        <div class="detail-row"><b>描述：</b><pre v-if="detailItem.description" v-html="sanitizeHtml(detailItem.description)"></pre><span v-else>—</span></div>
        <div class="detail-row"><b>提示词预设：</b>
          <div v-if="parsedPresets(detailItem).length">
            <div v-for="(p, i) in parsedPresets(detailItem)" :key="i" class="preset-line">
              <n-tag size="small" :type="p.always_on ? 'warning' : (p.is_default ? 'success' : 'default')">
                {{ p.always_on ? "常驻(旧0号→触发词)" : (p.is_default ? "默认" : "按需") }}
              </n-tag>
              <b>{{ p.name }}</b>
              <span class="preset-content">{{ p.prompt }}</span>
            </div>
          </div>
          <span v-else>—</span>
        </div>
      </div>
    </n-modal>

    <!-- 大图详情（全屏：左侧封面，右侧字段信息） -->
    <ItemViewer v-model:show="previewShow" :images="coverImages" :index="coverIndex" @nav="onCoverNav" />
    <!-- 抓取封面选择（多张候选时弹出） -->
    <CoverPicker v-model:show="coverPickShow" :covers="coverPickCovers" :title="coverPickTitle" @pick="onCoverPick" />
    <CoverEditor v-model:show="coverEditorShow" :title="coverEditorTitle" @confirm="onCoverConfirm" />

    <!-- 编辑弹窗 -->
    <n-modal v-model:show="editShow" preset="card" :title="editTitle" class="lora-modal" :bordered="false">
      <n-form label-placement="top" class="edit-form">
        <div class="form-grid">
          <n-form-item label="名称（引用键）"><n-input v-model:value="editForm.name" placeholder="如 安魂曲" /></n-form-item>
          <n-form-item label="分类">
            <n-select v-model:value="editForm.category" :options="categoryOptions" />
          </n-form-item>
        </div>
        <div class="form-grid">
          <n-form-item label="全局启用">
            <n-switch v-model:value="editForm.enabled" />
            <span class="form-hint">关闭后任何工作流都不加载该 LoRA</span>
          </n-form-item>
          <n-form-item label="底模">
            <n-select v-model:value="editForm.base_model" :options="baseModelOptions" />
          </n-form-item>
        </div>
        <div class="form-grid">
          <n-form-item label="模型文件名"><n-input v-model:value="editForm.model_name" placeholder="xxx.safetensors" /></n-form-item>
        </div>
        <div class="form-grid">
          <n-form-item label="默认权重"><n-input-number v-model:value="editForm.weight" style="width:100%" /></n-form-item>
        </div>
        <n-form-item label="关键字（每行一个，可选；开启关键字搜索后才会用于匹配）"><n-input v-model:value="editForm.keywords" type="textarea" :rows="3" /></n-form-item>
        <n-form-item label="触发词（每行一个）"><n-input v-model:value="editForm.trigger_words" type="textarea" :rows="3" /></n-form-item>
        <n-form-item label="描述（供 LLM 理解）"><n-input v-model:value="editForm.description" type="textarea" :rows="3" /></n-form-item>
        <div class="form-grid">
          <n-form-item label="C 站链接"><n-input v-model:value="editForm.civitai_url" placeholder="https://civitai.com/models/xxx" /></n-form-item>
          <n-form-item label="封面图文件名"><n-input v-model:value="editForm.image" placeholder="存于 lora_assets/，可上传" /></n-form-item>
        </div>
        <n-form-item label="提示词预设（装扮/造型套组，可多套）">
          <div style="width:100%">
            <n-empty v-if="!editForm.presets_list || !editForm.presets_list.length" description="暂无预设，点下方「+ 添加预设」新增（如 默认装扮 / 女仆装）" style="padding: 8px 0" />
            <div v-for="(p, i) in (editForm.presets_list || [])" :key="i" class="preset-edit-row">
              <div class="preset-edit-head">
                <n-input v-model:value="p.name" placeholder="预设名（如 默认装扮 / 女仆装）" style="width: 220px" />
                <n-checkbox v-model:checked="p.is_default" @update:checked="onDefaultPreset(i)">默认预设</n-checkbox>
                <n-button size="small" type="error" quaternary @click="removePresetRow(i)">删除</n-button>
              </div>
              <n-input v-model:value="p.prompt" type="textarea" :rows="2" placeholder="该套预设要追加的提示词（可含逗号）" />
            </div>
            <n-button size="small" @click="addPresetRow" style="margin-top: 6px">+ 添加预设</n-button>
            <div class="form-hint">「每次都注入的词」请放上方「触发词」字段；这里只放装扮/造型套组。标记「默认预设」的那套会在未点名预设时自动套用，检测到换装时自动跳过。旧格式（[预设名|提示词]，含 0 号常驻）仍可识别，保存后统一升级为列表。</div>
          </div>
        </n-form-item>
        <n-form-item label="仅模型节点">
          <n-switch v-model:value="editForm.model_only" />
          <span class="form-hint">开启时只叠加 MODEL（兼容性最好）；关闭则同时影响 CLIP</span>
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="editShow = false">取消</n-button>
          <n-button type="primary" :loading="saving" @click="saveEdit">保存</n-button>
        </n-space>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useMessage, useDialog, NButton, NModal, NForm, NFormItem, NInput, NInputNumber, NSelect, NSwitch, NCheckbox, NTag, NSpace, NEmpty, NSpin, NRadioGroup, NRadioButton } from "naive-ui";
import { apiGet, apiPost } from "@/api/bridge";
import { parseAliases } from "@/utils/format";
import { sanitizeHtml } from "@/utils/sanitizeHtml";
import { useRefresh } from "@/composables/useRefresh";
import { useDevice } from "@/composables/useDevice";
import ItemViewer, { type ItemViewerField } from "@/components/ItemViewer.vue";
import CoverPicker from "@/components/CoverPicker.vue";
import CoverEditor from "@/components/CoverEditor.vue";
import { useCover } from "@/composables/useCover";

const message = useMessage();
const dialog = useDialog();
const { isMobile } = useDevice();
const loading = ref(false);
const saving = ref(false);
const loras = ref<any[]>([]);

// 底模选项（v7.0.5）：改为「底模库（配置项页）」动态提供 + 合并已有 LoRA 的历史值
const basemodelNames = ref<string[]>([]);
async function loadBasemodelNames() {
  try {
    const d = await apiGet("basemodels");
    basemodelNames.value = (Array.isArray(d?.items) ? d.items : [])
      .map((b: any) => String(b?.name || "").trim())
      .filter(Boolean);
  } catch {
    basemodelNames.value = [];
  }
}
const allBaseModelNames = computed(() =>
  Array.from(
    new Set([
      ...basemodelNames.value,
      ...loras.value.map((l: any) => String(l?.base_model || "").trim()).filter(Boolean),
    ])
  )
);
const baseModelOptions = computed(() => [
  { label: "（通用）", value: "" },
  ...allBaseModelNames.value.map((n) => ({ label: n, value: n })),
]);
const baseModelFilterOptions = computed(() => [
  { label: `全部 (${loras.value.length})`, value: "all" },
  ...allBaseModelNames.value.map((n) => ({ label: `${n} (${countByModel(n)})`, value: n })),
  { label: `通用 (${countByModel("__none__")})`, value: "__none__" },
]);
const categoryOptions = ["", "角色", "风格", "工具"].map((o) => ({ label: o || "（未分类）", value: o }));

// 底模分类筛选：all=全部；__none__=通用（base_model 为空）；其余=对应底模
const filterModel = ref("all");
// 分类筛选：all=全部；__none__=未分类；其余=对应分类
const filterCategory = ref("all");

// 关键词搜索（LoRA 越来越多，靠翻页找太慢）：匹配名称、关键字(keywords)、分类、
// 模型文件名、触发词、描述、底模。与底模 / 分类筛选叠加生效。
const searchText = ref("");
// 单条 LoRA 是否命中搜索词（空词视为全命中）
function loraMatches(l: any, kw: string): boolean {
  if (!kw) return true;
  const hay = [l.name, l.keywords, l.category, l.model_name, l.trigger_words, l.description, l.base_model]
    .map((v) => (Array.isArray(v) ? v.join(" ") : String(v ?? "")))
    .join(" ")
    .toLowerCase();
  return hay.includes(kw);
}
// 筛选后命中的 LoRA 在 loras 全量数组中的下标（操作按钮沿用全量 idx）；底模 + 分类 + 关键词三重过滤
const filteredIndexes = computed<number[]>(() => {
  const m = filterModel.value;
  const c = filterCategory.value;
  const kw = searchText.value.trim().toLowerCase();
  return loras.value
    .map((l, i) => ({ l, i }))
    .filter(({ l }) => {
      // 底模匹配
      const bm = (l.base_model || "").trim();
      let okModel = true;
      if (m === "__none__") okModel = bm === "";
      else if (m !== "all") okModel = bm === m;
      if (!okModel) return false;
      // 分类匹配
      const cat = (l.category || "").trim();
      if (c === "__none__") {
        if (cat !== "") return false;
      } else if (c !== "all") {
        if (cat !== c) return false;
      }
      // 关键词匹配
      return loraMatches(l, kw);
    })
    .map(({ i }) => i);
});

// ---- 批量启用 / 停用（v8.16.0）----
// 选中键优先用稳定 ID / 模板键，缺字段的老数据退回名称；只活在页面内存里，退出批量即清空。
const selectMode = ref(false);
const batching = ref(false);
const selected = ref<Set<string>>(new Set());
function loraKey(l: any, i: number): string {
  return String(l?.lora_id || l?.__template_key || l?.name || i);
}
function toggleSelectMode() {
  selectMode.value = !selectMode.value;
  if (!selectMode.value) selected.value = new Set();
}
function toggleSelected(key: string, on: boolean) {
  const next = new Set(selected.value);
  if (on) next.add(key); else next.delete(key);
  selected.value = next;
}
const visibleKeys = computed(() => filteredIndexes.value.map((i) => loraKey(loras.value[i], i)));
const allVisibleSelected = computed(() => visibleKeys.value.length > 0 && visibleKeys.value.every((k) => selected.value.has(k)));
const someVisibleSelected = computed(() => visibleKeys.value.some((k) => selected.value.has(k)));
function toggleSelectAllVisible(on: boolean) {
  const next = new Set(selected.value);
  for (const k of visibleKeys.value) { if (on) next.add(k); else next.delete(k); }
  selected.value = next;
}

// 底模归一化（v7.0.5）：与「底模库」动态名单大小写不敏感匹配，命中则用库里的规范名；
// 未命中不再清空（保留原值）——底模已动态化，未知值可能是用户自建条目或 C 站新写法。
function normalizeBaseModel(raw: string): string {
  const v = (raw || "").trim();
  if (!v) return "";
  const low = v.toLowerCase();
  const names = allBaseModelNames.value;
  for (const n of names) {
    if (n.toLowerCase() === low) return n;
  }
  // 容错前缀匹配（如 "anima v1" -> anima）
  for (const n of names) {
    if (low.startsWith(n.toLowerCase())) return n;
  }
  return v;
}

// 各底模分类的数量（用于筛选栏计数）
function countByModel(m: string): number {
  if (m === "all") return loras.value.length;
  if (m === "__none__") return loras.value.filter((l) => !((l.base_model || "").trim())).length;
  return loras.value.filter((l) => ((l.base_model || "").trim()) === m).length;
}

// 各分类的数量（用于筛选栏计数）
function countByCategory(c: string): number {
  if (c === "all") return loras.value.length;
  if (c === "__none__") return loras.value.filter((l) => !((l.category || "").trim())).length;
  return loras.value.filter((l) => ((l.category || "").trim()) === c).length;
}

async function load() {
  loading.value = true;
  // 先取底模库名单，再做存量归一化（否则首次加载时名单为空会把历史值原样保留）
  await loadBasemodelNames();
  try {
    const cfg = await apiGet("config");
    loras.value = Array.isArray(cfg.loras) ? cfg.loras : [];
    // 归一化存量底模（修正早期抓取存下的大写/非法值，如 "Anima"）
    loras.value = loras.value.map((l) => {
      const bm = normalizeBaseModel(l.base_model || "");
      if (bm !== (l.base_model || "").trim()) return { ...l, base_model: bm };
      return l;
    });
  } catch (e: any) {
    message.error(e.message || "加载 LoRA 失败");
  } finally {
    loading.value = false;
  }
}

function aliasFirst(raw: string): string {
  const a = parseAliases(raw);
  return a.length ? a[0] : "—";
}

// ---- 导出（v7.7.89）：LoRA 库整表导出为 JSON（纯前端，数据来自 config.loras）----
const exporting = ref(false);
function exportLoras() {
  if (!loras.value.length) { message.warning("LoRA 库为空，无需导出"); return; }
  exporting.value = true;
  try {
    const d = new Date();
    const p = (x: number) => String(x).padStart(2, "0");
    const payload = {
      kind: "comfyui_anima_loras",
      version: 1,
      exported_at: `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`,
      count: loras.value.length,
      items: loras.value,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `loras_export_${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}.json`;
    a.click();
    URL.revokeObjectURL(url);
    message.success(`已导出 ${loras.value.length} 条 LoRA`);
  } catch (e: any) {
    message.error(e?.message || "导出失败");
  } finally {
    exporting.value = false;
  }
}

// 大图详情（全屏：左侧封面，右侧字段信息）；封面导航列表
const previewShow = ref(false);
const coverImages = ref<{ fname: string; title: string; fields: ItemViewerField[] }[]>([]);
const coverIndex = ref(0);

function buildCover(l: any): { fname: string; title: string; fields: ItemViewerField[] } {
  const fields: ItemViewerField[] = [
    { key: "名称", value: l.name },
    { key: "分类", value: l.category?.trim() || "未分类" },
    { key: "关键字", value: parseAliases(l.keywords || "").join(" / ") || "—" },
    { key: "底模", value: l.base_model?.trim() || "通用" },
    { key: "模型", value: l.model_name?.trim() || "—" },
    { key: "默认权重", value: l.weight ?? 1 },
    { key: "触发词", value: l.trigger_words?.trim() || "—" },
    { key: "提示词预设", value: parsedPresets(l).map((p: any) => `${p.name}${p.is_default ? "（默认）" : ""}${p.always_on ? "（常驻/旧0号）" : ""}：${p.prompt}`).join("\n") || "—" },
    { key: "描述", value: l.description?.trim() || "", html: true },
    { key: "封面文件", value: l.image || "—" },
  ];
  if (l.civitai_url) fields.push({ key: "C 站", value: l.civitai_url, href: l.civitai_url });
  return { fname: l.image || "", title: l.name || "", fields };
}

// 打开大图（支持左右箭头在封面列表间导航）
function openImage(idx: number) {
  const l = loras.value[idx];
  if (!l) return;
  if (!l.image) { message.warning("该 LoRA 暂无封面"); return; }
  coverImages.value = loras.value.map(buildCover);
  coverIndex.value = idx;
  previewShow.value = true;
}

// 导航：左右切换（边界由 ItemViewer 禁用箭头 + 此处 clamp 双重保护）
function onCoverNav(delta: number) {
  const ni = coverIndex.value + delta;
  if (ni < 0 || ni >= coverImages.value.length) return;
  coverIndex.value = ni;
}

// 详情
const detailShow = ref(false);
const detailItem = ref<any>(null);
function showDetail(idx: number) {
  detailItem.value = loras.value[idx] || null;
  detailShow.value = true;
}

// 编辑
const editShow = ref(false);
const editTitle = ref("编辑 LoRA");
const editIndex = ref(-1);
const editForm = reactive<Record<string, any>>({});

function openForm(idx: number, prefill?: any) {
  const isNew = idx < 0 || idx >= loras.value.length;
  editTitle.value = (isNew ? "新增" : "编辑") + " LoRA";
  editIndex.value = idx;
  const l = prefill ? prefill : (isNew ? { weight: 1 } : (loras.value[idx] || {}));
  Object.keys(editForm).forEach((k) => delete editForm[k]);
  Object.assign(editForm, JSON.parse(JSON.stringify({
    name: l.name || "",
    category: l.category || "",
    base_model: l.base_model || "",
    model_name: l.model_name || "",
    weight: l.weight ?? 1,
    keywords: l.keywords || "",
    trigger_words: l.trigger_words || "",
    description: l.description || "",
    civitai_url: l.civitai_url || "",
    image: l.image || "",
    presets: l.presets || "",
    presets_list: normalizePresets(Array.isArray(l.presets_list) && l.presets_list.length ? l.presets_list : l.presets),
    model_only: l.model_only !== false,
    enabled: l.enabled !== false,
  })));
  editShow.value = true;
}

// 预设归一：结构化列表 / 旧文本 [名|词] → [{name, prompt, is_default}]
function normalizePresets(raw: any): any[] {
  const out: any[] = [];
  const fromList = (arr: any[]) => {
    for (const p of arr || []) {
      if (!p || typeof p !== "object") continue;
      const name = String(p.name || "").trim();
      if (!name) continue;
      out.push({
        name,
        prompt: String(p.prompt ?? p.positive ?? "").trim(),
        is_default: !!p.is_default,
        always_on: !!p.always_on || name === "0",
      });
    }
  };
  if (Array.isArray(raw)) {
    fromList(raw);
    return out;
  }
  const s = String(raw || "");
  for (const m of s.matchAll(/\[([^\[\]]*)\]/g)) {
    const blk = String(m[1] || "").trim();
    if (!blk || !blk.includes("|")) continue;
    const i = blk.indexOf("|");
    const name = blk.slice(0, i).trim();
    const prompt = blk.slice(i + 1).trim();
    if (name) out.push({ name, prompt, is_default: false, always_on: name === "0" });
  }
  return out;
}

function addPresetRow() {
  if (!Array.isArray(editForm.presets_list)) editForm.presets_list = [];
  editForm.presets_list.push({ name: "", prompt: "", is_default: false });
}
function removePresetRow(i: number) {
  if (!Array.isArray(editForm.presets_list)) return;
  editForm.presets_list.splice(i, 1);
}
// 「默认预设」同一 LoRA 只允许一个
function onDefaultPreset(i: number) {
  if (!Array.isArray(editForm.presets_list)) return;
  editForm.presets_list.forEach((p: any, j: number) => { p.is_default = j === i; });
}

// 展示用：解析后的预设（列表优先，回退旧文本）
function parsedPresets(l: any): any[] {
  if (!l) return [];
  return normalizePresets(Array.isArray(l.presets_list) && l.presets_list.length ? l.presets_list : l.presets);
}

function addLora() { openForm(-1); }
function editLora(idx: number) { openForm(idx); }

async function saveEdit() {
  if (!editForm.name || !editForm.name.trim()) { message.warning("名称必填"); return; }
  editForm.name = editForm.name.trim();
  saving.value = true;
  try {
    const tplKey = (loras.value[editIndex.value] && loras.value[editIndex.value].__template_key) || "default";
    // 预设列表：过滤空行；旧的 0 号常驻语义已归触发词，保存时不再写回
    const plist = (Array.isArray(editForm.presets_list) ? editForm.presets_list : [])
      .filter((p: any) => String(p?.name || "").trim())
      .map((p: any) => ({
        name: String(p.name || "").trim(),
        prompt: String(p.prompt || "").trim(),
        is_default: !!p.is_default,
      }));
    const v = { ...editForm, __template_key: tplKey, presets_list: plist };
    if (editIndex.value < 0 || editIndex.value >= loras.value.length) {
      loras.value.unshift(v);
    } else {
      loras.value[editIndex.value] = { ...loras.value[editIndex.value], ...v };
    }
    await apiPost("config", { config: { loras: loras.value } });
    message.success("LoRA 已保存");
  } catch (e: any) {
    message.error(e.message || "保存失败");
  } finally {
    saving.value = false;
    editShow.value = false; // 无论成功失败都关闭弹窗（失败已有错误提示）
  }
}

// 批量/单条切换全局启用开关：乐观更新 + 整表写回（沿用本页 saveEdit 的 config 口径）
async function batchSetEnabled(enabled: boolean) {
  if (!selected.value.size || batching.value) return;
  const keys = new Set(selected.value);
  const doSave = async () => {
    batching.value = true;
    try {
      loras.value = loras.value.map((l, i) => keys.has(loraKey(l, i)) ? { ...l, enabled } : l);
      await apiPost("config", { config: { loras: loras.value } });
      message.success(`已${enabled ? "启用" : "停用"} ${keys.size} 个 LoRA`);
      selected.value = new Set();
    } catch (e: any) {
      message.error(e?.message || "保存失败");
      await load(); // 失败回滚，避免界面显示与实际配置不一致
    } finally {
      batching.value = false;
    }
  };
  if (enabled) { await doSave(); return; }
  dialog.warning({
    title: "批量停用 LoRA",
    content: `确定停用选中的 ${keys.size} 个 LoRA 吗？停用后所有工作流都不再加载它们。`,
    positiveText: "停用",
    negativeText: "取消",
    onPositiveClick: doSave,
  });
}

function toggleOne(idx: number) {
  const l = loras.value[idx];
  if (!l) return;
  selected.value = new Set([loraKey(l, idx)]);
  void batchSetEnabled(l.enabled === false);
}

function removeLora(idx: number) {
  const l = loras.value[idx] || {};
  dialog.warning({
    title: "删除 LoRA",
    content: `确定要删除 LoRA「${l.name || ""}」吗？此操作不可恢复！`,
    positiveText: "删除",
    negativeText: "取消",
    onPositiveClick: () => {
      // 先同步从前端列表移除（乐观更新），再后台保存；
      // onPositiveClick 立即 resolve，确保确认弹窗必定关闭，保存结果以 message 反馈。
      loras.value.splice(idx, 1);
      apiPost("config", { config: { loras: loras.value } })
        .then(() => message.success("LoRA 已删除"))
        .catch((e: any) => {
          message.error(e && e.message ? e.message : "删除失败");
          load(); // 保存失败则重新拉取，还原列表
        });
    },
  });
}

// 抓取封面选择（多张候选时弹出）
const coverPickShow = ref(false);
const coverPickCovers = ref<string[]>([]);
const coverPickTitle = ref("");
let coverPickOnPick: ((name: string) => void) | null = null;

function onCoverPick(name: string) {
  if (coverPickOnPick) coverPickOnPick(name);
  coverPickOnPick = null;
}

// 应用抓取结果并保存
function applyLoraFetch(idx: number, l: any, updates: Record<string, any>) {
  loras.value[idx] = { ...l, ...updates };
  loras.value = [...loras.value];
  apiPost("config", { config: { loras: loras.value } }).then(() => {
    message.success("抓取完成并已保存");
  }).catch((e: any) => message.error(e.message || "保存失败"));
}

function fetchLora(idx: number) {
  const l = loras.value[idx];
  if (!l) return;
  if (!l.civitai_url) { message.warning("请先填写 C 站链接"); return; }
  message.loading("正在抓取…", { duration: 60000 });
  apiPost("lora/fetch", { url: l.civitai_url }, { timeout: 60000 }).then((d) => {
    if (!d || !d.fetched) throw new Error("未抓取到数据");
    const updates: Record<string, any> = {};
    if (d.trigger_words) updates.trigger_words = d.trigger_words;
    if (d.description) updates.description = d.description;
    if (d.base_model) updates.base_model = d.base_model;
    // C 站标题并入关键字（若不存在）：关键字可能为换行/逗号分隔，避免重复
    if (d.title) {
      const oldKw = String(l.keywords || "").trim();
      const kwList = oldKw ? oldKw.split(/[,，\n\r]+/).map((s) => s.trim()).filter(Boolean) : [];
      if (!kwList.includes(d.title)) {
        updates.keywords = oldKw ? oldKw + "\n" + d.title : d.title;
      }
    }
    const covers = (Array.isArray(d.images) && d.images.length) ? d.images : (d.image ? [d.image] : []);
    // 底模兜底归一化：C 站可能返回 "Anima" 等大写，需转小写并与白名单匹配，
    // 否则与编辑下拉 / 底模筛选的小写选项对不上。
    if (updates.base_model) updates.base_model = normalizeBaseModel(updates.base_model);
    if (covers.length > 1) {
      // 多张候选 → 弹封面选择
      coverPickCovers.value = covers;
      coverPickTitle.value = `为「${l.name || "LoRA"}」选择封面`;
      coverPickOnPick = (chosen) => applyLoraFetch(idx, l, { ...updates, image: chosen });
      coverPickShow.value = true;
      return;
    }
    if (covers.length === 1) updates.image = covers[0];
    applyLoraFetch(idx, l, updates);
  }).catch((e: any) => message.error(e.message || "抓取失败"));
}

// 封面设置：卡片拖拽 / 弹窗（本地文件或图片直链）统一走 applyCover
const coverEditorShow = ref(false);
const coverEditorTitle = ref("");
let coverEditorTarget = -1;
const coverDragIdx = ref(-1);
const { uploadFile } = useCover();

async function applyCover(idx: number, name: string) {
  const l = loras.value[idx];
  if (!l) return;
  l.image = name;
  loras.value = [...loras.value];
  try {
    await apiPost("config", { config: { loras: loras.value } });
    message.success("封面已设置");
  } catch (e: any) {
    message.error(e.message || "保存失败");
  }
}

function openCoverEditor(idx: number) {
  const l = loras.value[idx];
  if (!l) return;
  coverEditorTarget = idx;
  coverEditorTitle.value = `为「${l.name || "LoRA"}」设置封面`;
  coverEditorShow.value = true;
}

async function onDropCover(idx: number, ev: DragEvent) {
  coverDragIdx.value = -1;
  const file = Array.from(ev.dataTransfer?.files || []).find((f: File) => f.type.startsWith("image/"));
  if (!file) {
    message.warning("请拖入图片文件");
    return;
  }
  const name = await uploadFile(file);
  if (name) await applyCover(idx, name);
}

async function onCoverConfirm(name: string) {
  if (coverEditorTarget >= 0) await applyCover(coverEditorTarget, name);
  coverEditorTarget = -1;
}

useRefresh(load);
onMounted(load);
</script>

<style scoped>
.loras-view {
  height: 100%;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.view-head { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 16px; flex: 0 0 auto; }
.view-head h2 { margin: 0 0 4px; }
.view-head p { margin: 0; color: var(--text-sub); font-size: 13px; }
.view-actions { display: flex; gap: 8px; }
.batch-bar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; padding: 8px 12px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-panel); flex: 0 0 auto; }
.batch-count { font-size: 13px; font-weight: 600; }
.batch-hint { color: var(--text-sub); font-size: 12px; }
.filter-bar { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; flex: 0 0 auto; flex-wrap: wrap; }
.filter-label { color: var(--text-sub); font-size: 13px; }
.filter-hint { color: var(--text-sub); font-size: 12px; }
/* 搜索框：窄屏占满一行，宽屏固定宽度不挤压筛选按钮 */
.filter-search { width: 100%; max-width: 340px; flex: 1 1 220px; }
/* radio-group 内按钮自动换行：长选项在窄屏不溢出 */
.filter-radios { display: flex; flex-wrap: wrap; gap: 4px; }
.filter-radios :deep(.n-radio-group) { flex-wrap: wrap; gap: 4px; }
.filter-radios :deep(.n-radio-button) { flex: 0 0 auto; }
.lora-scroll { flex: 1 1 auto; min-height: 0; overflow: auto; padding-right: 4px; }
.card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }
.lora-card {
  border: 1px solid var(--border-color);
  border-radius: 10px;
  background: var(--bg-panel);
  overflow: hidden;
}
.lora-card.is-disabled { opacity: 0.62; border-style: dashed; }
.card-cover { position: relative; aspect-ratio: 3 / 4; cursor: zoom-in; background: var(--bg-body); display: flex; align-items: center; justify-content: center; overflow: hidden; }
.card-check { position: absolute; top: 8px; left: 8px; z-index: 2; }
.card-cover.is-drag { outline: 2px dashed var(--accent); outline-offset: -2px; background: rgba(0, 122, 255, 0.08); }
.cover-drop-tip { position: absolute; top: 8px; left: 50%; transform: translateX(-50%); font-size: 12px; color: var(--accent); background: var(--bg-panel); padding: 2px 8px; border-radius: 6px; opacity: 0; transition: opacity 0.15s; pointer-events: none; }
.card-cover.is-drag .cover-drop-tip { opacity: 1; }
.card-cover img { width: 100%; height: 100%; object-fit: cover; display: block; }
.cover-empty { color: var(--text-sub); font-size: 12px; }
.card-body { padding: 12px; display: flex; flex-direction: column; gap: 8px; }
.card-title { font-weight: 600; font-size: 15px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.card-alias { color: var(--text-sub); font-size: 12px; }
.card-meta { display: flex; align-items: center; gap: 8px; font-size: 12px; }
.civ-link { color: var(--accent); text-decoration: none; font-size: 12px; }
.card-actions { display: flex; gap: 6px; flex-wrap: wrap; }
.edit-form { max-height: 65vh; overflow: auto; padding-right: 4px; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.form-hint { color: var(--text-sub); font-size: 12px; margin-left: 8px; }
.preset-edit-row { border: 1px solid var(--border); border-radius: 8px; padding: 8px; margin-bottom: 8px; }
.preset-edit-head { display: flex; align-items: center; gap: 10px; margin-bottom: 6px; }
.preset-line { display: flex; align-items: center; gap: 8px; padding: 2px 0; }
.detail { display: flex; flex-direction: column; gap: 10px; }
.detail-row { font-size: 13px; }
.detail-row pre { margin: 4px 0 0; white-space: pre-wrap; word-break: break-all; font-family: inherit; color: var(--text-sub); }

@media (max-width: 768px) {
  .loras-view { padding: 0; }
  .view-head { flex-direction: column; align-items: stretch; gap: 10px; }
  .view-actions { flex-wrap: wrap; }
  .view-actions :deep(.n-button) { flex: 1 1 auto; }
  .filter-bar { flex-direction: column; align-items: stretch; }
  .lora-scroll { padding-right: 0; }
  .card-grid { grid-template-columns: 1fr; }
  .form-grid { grid-template-columns: 1fr; }
}
</style>
