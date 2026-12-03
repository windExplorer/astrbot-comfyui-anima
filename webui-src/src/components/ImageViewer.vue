<template>
  <teleport to="body">
    <div v-if="show" class="iviewer" @click.self="onClose">
      <button class="iv-close" @click="onClose" aria-label="关闭">✕</button>
      <div class="iv-body" @click.self="onClose">
        <button v-if="canNav" class="iv-nav iv-nav-prev" :disabled="navPrevDisabled" @click="onNav(-1)" aria-label="上一张">‹</button>
        <div v-if="canNav" class="iv-counter">{{ navIndex + 1 }} / {{ navTotal }}</div>
        <!-- 图片区：点击图片之外的空白（含图四周留白）关闭 -->
        <div class="iv-imgs" :data-pair="isPair ? '1' : '0'" :data-mref="isMultiRef ? '1' : '0'" @click="onClose">
          <!-- 参考图（图生图源图）：单张沿用原布局；多张时横向排布 -->
          <figure v-if="isPair && !isMultiRef" class="iv-fig">
            <div class="iv-imgwrap">
              <img v-if="refSrc" :src="refSrc" alt="参考图" @click="swapPair" />
              <div v-else class="iv-loading">加载参考图…</div>
            </div>
            <figcaption class="iv-cap ref">参考图{{ refDim ? ` ${refDim}` : "" }}</figcaption>
          </figure>
          <!-- 多张参考图：并排缩略，点击可交换到主图位 -->
          <div v-if="isPair && isMultiRef" class="iv-refs">
            <figure v-for="(r, i) in refSrcs" :key="i" class="iv-fig iv-fig-ref">
              <div class="iv-imgwrap">
                <img v-if="r.src" :src="r.src" :alt="`参考图${i + 1}`" @click="swapPair(i)" />
                <div v-else class="iv-loading">参考图{{ i + 1 }}…</div>
              </div>
              <figcaption class="iv-cap ref">参考图{{ i + 1 }}{{ r.dim ? ` ${r.dim}` : "" }}</figcaption>
            </figure>
          </div>
          <!-- 结果图 -->
          <figure class="iv-fig">
            <div class="iv-imgwrap">
              <img v-if="mainSrc" :src="mainSrc" alt="图片" :class="{ 'iv-nsfw-blur': mainBlurred }" />
              <div v-else class="iv-loading">加载中…</div>
              <button v-if="mainBlurred" class="iv-nsfw-reveal" @click.stop="revealMain">🔞 点击查看</button>
            </div>
            <figcaption class="iv-cap">{{ isPair ? "结果图" : typeText }}</figcaption>
          </figure>
        </div>
        <button v-if="canNav" class="iv-nav iv-nav-next" :disabled="navNextDisabled" @click="onNav(1)" aria-label="下一张">›</button>

        <!-- 信息面板（手机端为底部抽屉：默认收起露把手，点按或下滑手势展开/收起） -->
        <aside class="iv-info" :class="{ collapsed: infoCollapsed }" ref="infoEl">
          <button
            class="iv-info-handle"
            @click.stop="onHandleTap"
            @touchstart.passive="onHandleTouchStart"
            @touchmove.stop.prevent="onHandleTouchMove"
            @touchend.passive="onHandleTouchEnd"
            aria-label="收起或展开详情"
          >
            <span class="iv-info-handle-bar"></span>
            <span class="iv-info-handle-label">{{ infoCollapsed ? "▲ 展开详情" : "▼ 收起详情" }}</span>
          </button>
          <template v-if="item">
            <div class="iv-actions">
              <button v-if="!isTrash" class="iv-star" :class="{ on: item.starred }" @click="onStar(item)">★ {{ item.starred ? "已收藏" : "收藏" }}</button>
              <button v-if="!isTrash" class="iv-dl" :disabled="downloading" @click="onDownload">{{ downloading ? "下载中…" : "⬇ 下载原图" }}</button>
              <button v-if="isNsfw && !isTrash" class="iv-blur" :class="{ on: mainBlurred }" @click="onToggleBlur">{{ blurBtnLabel }}</button>
              <n-button v-if="!isTrash" size="small" type="error" ghost @click="onDelete(item)">删除</n-button>
              <n-button v-if="isTrash" size="small" type="success" @click="onRestore(item)">恢复</n-button>
              <n-button v-if="isTrash" size="small" type="error" ghost @click="onPurge(item)">彻底删除</n-button>
            </div>
            <div class="iv-row iv-row-sha"><span class="k">SHA</span><span class="v">
              <code class="iv-sha" :title="fullSha ? '点击复制' : ''" @click="copySha">{{ fullSha || "—" }}</code>
            </span></div>
            <div class="iv-row"><span class="k">类型</span><span class="v">{{ typeText }}</span></div>
            <div v-if="item.ext" class="iv-row"><span class="k">后缀</span><span class="v">.{{ item.ext }}</span></div>
            <div v-if="item.nsfw != null" class="iv-row"><span class="k">NSFW</span><span class="v">
              {{ item.nsfw ? "是" : "否" }}<template v-if="item.nsfw_score != null && item.nsfw_score > 0">（{{ (item.nsfw_score * 100).toFixed(1) }}%）</template>
              <button class="iv-check" :disabled="checking" @click="onCheckNsfw">{{ item.nsfw_checked ? "重新检测" : "检测" }}</button>
              <button v-if="!item.nsfw" class="iv-check" :disabled="settingNsfw" @click="onSetNsfw(true)">标记为 NSFW</button>
              <button v-else class="iv-check" :disabled="settingNsfw" @click="onSetNsfw(false)">取消 NSFW</button>
            </span></div>
            <div v-if="item.nsfw == null" class="iv-row"><span class="k">NSFW</span><span class="v">未检测
              <button class="iv-check" :disabled="checking" @click="onCheckNsfw">{{ checking ? "检测中…" : "检测" }}</button>
              <button class="iv-check" :disabled="settingNsfw" @click="onSetNsfw(true)">标记为 NSFW</button>
            </span></div>
            <div v-if="!isTrash" class="iv-row iv-row-tags"><span class="k">标签</span><span class="v iv-tags">
              <template v-if="item.tags && item.tags.length">
                <n-tag v-for="t in item.tags" :key="t" size="small" :color="tagColor(t)" closable @close="removeTag(t)" class="iv-tag">{{ t }}</n-tag>
              </template>
              <span v-else class="iv-tag-empty">无</span>
              <span class="iv-tag-add">
                <n-input v-model:value="newTag" size="small" placeholder="加标签后回车" style="width:140px" @keyup.enter="addTag" />
              </span>
            </span></div>
            <!-- v7.1.0：输入尺寸（请求尺寸）与放大倍率；老图无这两项数据 → 不显示假值 -->
            <div v-if="item.in_w && item.in_h" class="iv-row">
              <span class="k">输入尺寸</span>
              <span class="v">{{ item.in_w }} × {{ item.in_h }}</span>
            </div>
            <div v-if="item.upscale" class="iv-row"><span class="k">放大</span><span class="v">{{ item.upscale }}</span></div>
            <div v-if="item.w && item.h" class="iv-row"><span class="k">尺寸</span><span class="v">{{ item.w }} × {{ item.h }}</span></div>
            <div v-if="item.size_bytes != null" class="iv-row"><span class="k">大小</span><span class="v">{{ fmtBytes(item.size_bytes) }}</span></div>
            <div v-if="item.cost_sec != null" class="iv-row"><span class="k">耗时</span><span class="v">{{ fmtDuration(item.cost_sec) }}</span></div>
            <div v-if="item.created_at" class="iv-row"><span class="k">出图时间</span><span class="v">{{ fmtDateTime(item.created_at) }}</span></div>
            <div v-if="item.user_name" class="iv-row"><span class="k">用户名</span><span class="v">{{ item.user_name }}</span></div>
            <div v-if="item.user_id" class="iv-row"><span class="k">用户ID</span><span class="v">{{ item.user_id }}</span></div>
            <div v-if="item.group_id" class="iv-row"><span class="k">群号</span><span class="v">{{ item.group_id }}</span></div>
            <div v-if="item.group_name" class="iv-row"><span class="k">群名</span><span class="v">{{ item.group_name }}</span></div>
            <div v-if="item.seed != null" class="iv-row"><span class="k">Seed</span><span class="v">{{ item.seed }}</span></div>
            <div v-if="item.workflow" class="iv-row"><span class="k">工作流</span><span class="v">{{ item.workflow }}</span></div>
            <div v-if="lorasList.length || (item.platform || 'comfyui') === 'comfyui'" class="iv-row"><span class="k">LoRA</span><span class="v">{{ lorasList.length ? lorasText : "未使用" }}</span></div>
            <div v-if="item.cfg != null" class="iv-row"><span class="k">CFG</span><span class="v">{{ item.cfg }}</span></div>
            <div v-if="item.steps != null" class="iv-row"><span class="k">步数</span><span class="v">{{ item.steps }}</span></div>
            <div v-if="item.denoise != null" class="iv-row"><span class="k">Denoise</span><span class="v">{{ item.denoise }}</span></div>
            <div v-for="ep in extraParams" :key="ep.k" class="iv-row"><span class="k">{{ ep.label }}</span><span class="v">{{ ep.v }}</span></div>
            <div v-if="item.use_count != null" class="iv-row"><span class="k">使用次数</span><span class="v">{{ item.use_count }}</span></div>
            <div v-if="item.platform" class="iv-row"><span class="k">平台</span><span class="v">
              <template v-if="item.platform_name">{{ item.platform_name }}</template><template v-if="item.platform_name && item.platform"> · </template>{{ item.platform }}<template v-if="item.model"> / {{ item.model }}</template>
            </span></div>
            <div class="iv-gen">
              <section v-if="item && item.trigger_msg" class="iv-gen-sec">
                <div class="gt">触发词</div>
                <div class="gv">{{ item.trigger_msg }}</div>
              </section>
              <section class="iv-gen-sec">
                <div class="gt">正向提示词</div>
                <div class="gv">{{ item.prompt_raw || item.prompt || "（无）" }}</div>
              </section>
              <section v-if="item && item.negative" class="iv-gen-sec">
                <div class="gt">负面提示词</div>
                <div class="gv">{{ item.negative }}</div>
              </section>
            </div>
            <button class="iv-detail-btn" @click="showDetail = true">📋 弹窗查看完整生成详情（触发词 / 提示词 / 负面词 / 工作流）</button>
          </template>
          <div v-else class="iv-loading">加载信息…</div>
        </aside>
      </div>
    </div>
  </teleport>

  <!-- 生成详情弹窗：独立 teleport 到 body，z-index(10001) 高于大图查看器(9999)，避免被遮挡 -->
  <teleport to="body">
    <div v-if="showDetail" class="iv-detail-mask" @click.self="showDetail = false">
      <div class="iv-detail-box">
        <div class="iv-detail-head">
          <span>生成详情</span>
          <button class="iv-detail-close" @click="showDetail = false" aria-label="关闭">✕</button>
        </div>
        <div class="iv-detail-body">
          <section v-if="item && item.workflow" class="iv-detail-sec">
            <div class="dt">工作流</div>
            <div class="dv">{{ item.workflow }}</div>
          </section>
          <section v-if="item && item.trigger_msg" class="iv-detail-sec">
            <div class="dt">触发消息</div>
            <div class="dv">{{ item.trigger_msg }}</div>
          </section>
          <section class="iv-detail-sec">
            <div class="dt">正向提示词</div>
            <div class="dv">{{ item.prompt_raw || item.prompt || "（无）" }}</div>
          </section>
          <section v-if="item && item.negative" class="iv-detail-sec">
            <div class="dt">负面提示词</div>
            <div class="dv">{{ item.negative }}</div>
          </section>
        </div>
      </div>
    </div>
  </teleport>
</template>

<script setup lang="ts">
import { computed, ref, watch, onMounted, onUnmounted } from "vue";
import { NButton, NInput, NSpace, NTag, useDialog, useMessage } from "naive-ui";
import { apiGet, apiPost, isStandaloneMode, standaloneImgUrl } from "@/api/bridge";
import { fmtBytes, fmtDuration, fmtDateTime } from "@/utils/format";

const message = useMessage();
const dialog = useDialog();

interface ViewerImage {
  sha?: string;
  sha256?: string;
  ref_sha256?: string;
  /** 多张参考图 sha（逗号串由后端提供，前端拆分为数组） */
  ref_sha256s?: string[];
  source?: string;
  is_img2img?: boolean;
  prompt?: string;
  prompt_raw?: string;
  trigger_msg?: string;
  workflow?: string;
  w?: number;
  h?: number;
  /** v7.1.0：请求尺寸（注入工作流的宽高） */
  in_w?: number;
  in_h?: number;
  /** v7.1.0：放大倍率说明，如「4×（4x-UltraSharp.pth）」 */
  upscale?: string;
  /** 归档文件后缀（不含点），如 avif / png / webp */
  ext?: string;
  size_bytes?: number;
  cost_sec?: number;
  created_at?: number | string;
  user_name?: string;
  user_id?: string;
  group_id?: string;
  group_name?: string;
  seed?: number | string;
  denoise?: number;
  cfg?: number;
  steps?: number;
  platform?: string;
  platform_name?: string;
  model?: string;
  negative?: string;
  loras?: string | any[];
  extra?: string;
  use_count?: number;
  starred?: boolean;
  status?: number;
  nsfw?: boolean;
  nsfw_score?: number;
  nsfw_blur?: number | null;
  nsfw_checked?: boolean;
  tags?: string[];
}

const props = defineProps<{
  show: boolean;
  /** 主图 sha */
  sha?: string;
  /** 初始元数据（可选，打开后会自动拉取最新） */
  item?: ViewerImage | null;
  /** 图生图参考图 sha（可选） */
  refSha?: string;
  /** 是否回收站模式（显示恢复/彻底删除） */
  isTrash?: boolean;
  /** 全局 NSFW 模糊开关（图库页的「一键模糊」），默认开启。关闭后大图不模糊（单图强制模糊除外） */
  blurGlobal?: boolean;
  /** 导航列表（同一批图片，用于上一张/下一张）。提供后显示左右箭头与计数 */
  images?: Array<{ sha?: string; item?: ViewerImage | null; refSha?: string }>;
  /** 当前在 images 中的索引 */
  index?: number;
}>();

const emit = defineEmits<{
  (e: "update:show", v: boolean): void;
  (e: "star", item: any): void;
  (e: "delete", item: any): void;
  (e: "restore", item: any): void;
  (e: "purge", item: any): void;
  (e: "nav", delta: number): void;
}>();

const mainSrc = ref("");
const refSrc = ref("");
// 参考图的图库记录（v7.7.22）：meta 里带 w/h，用于在「参考图」标签旁显示尺寸
const refMeta = ref<any>(null);
const refDim = computed(() => {
  const m = refMeta.value;
  return m && m.w && m.h ? `${m.w}×${m.h}` : "";
});
// v7.8.7：多张参考图。ref_sha256 为逗号串（单张时是裸 sha），此处拆成数组。
// 每张 { src, dim }，与单图路径的 refSrc/refMeta 并存，互不影响。
const refSrcs = ref<Array<{ src: string; dim: string }>>([]);
// 从 sha 串/数组拆出参考图 sha 列表（去空；单张返回 1 项）
function refShaList(raw: string | string[] | undefined | null): string[] {
  if (Array.isArray(raw)) return raw.map((s) => String(s || "").trim()).filter(Boolean);
  if (!raw) return [];
  return String(raw).split(",").map((s: string) => s.trim()).filter(Boolean);
}
const item = ref<ViewerImage | null>(null);
// 当前主图对应的参考图 sha 列表（优先 prop，其次 item 元数据）
const currentRefShas = computed(() =>
  refShaList(props.refSha || (item.value && (item.value as any).ref_sha256s) || (item.value && item.value.ref_sha256))
);
const isMultiRef = computed(() => currentRefShas.value.length > 1);
// 生成详情弹窗（触发词/提示词/负面词）：独立 teleport 到 body，z-index 高于大图(9999)避免被遮挡
const showDetail = ref(false);
// 手机端信息抽屉折叠状态：默认收起（先看大图，想看详情再展开），关闭查看器时复位
const infoCollapsed = ref(true);
// 抽屉把手下滑手势：展开状态下往下拖超过阈值即收起（跟随手指位移）
const infoEl = ref<HTMLElement | null>(null);
let _hTouchY = 0;
let _hDragDy = 0;
let _hDragging = false;
let _hSuppressTap = false;
function onHandleTap() {
  if (_hSuppressTap) return;
  infoCollapsed.value = !infoCollapsed.value;
}
function onHandleTouchStart(e: TouchEvent) {
  _hTouchY = e.touches[0].clientY;
  _hDragDy = 0;
  _hDragging = !infoCollapsed.value; // 仅展开状态下支持下滑收起
}
function onHandleTouchMove(e: TouchEvent) {
  if (!_hDragging || !infoEl.value) return;
  _hDragDy = Math.max(0, e.touches[0].clientY - _hTouchY);
  infoEl.value.style.transform = `translateY(${_hDragDy}px)`;
}
function onHandleTouchEnd() {
  if (!_hDragging) return;
  _hDragging = false;
  if (infoEl.value) infoEl.value.style.transform = "";
  if (_hDragDy > 56) infoCollapsed.value = true;
  // 吞掉紧随其后的合成 click，避免二次翻转
  _hSuppressTap = true;
  setTimeout(() => { _hSuppressTap = false; }, 400);
}
watch(
  () => props.show,
  (v) => {
    if (!v) {
      showDetail.value = false;
      infoCollapsed.value = true;
    }
  },
);

const isPair = computed(() => {
  if (isMultiRef.value) {
    return Boolean(mainSrc.value && refSrcs.value.some((r) => r.src));
  }
  const rs = props.refSha || (item.value && item.value.ref_sha256);
  return Boolean(rs && mainSrc.value && refSrc.value);
});

const fullSha = computed(() => {
  return item.value?.sha256 || props.sha || "";
});

const typeText = computed(() => {
  const it = item.value;
  if (!it) return "图片";
  if (it.is_img2img) return "图生图";
  if (it.source === "ref") return "参考图";
  if (it.source === "user") return "用户图";
  return "文生图";
});

// 图库记录里的 LoRA（含权重）：DB 存 JSON 字符串，兼容旧数据（仅名字列表）
const lorasList = computed<Array<any>>(() => {
  const raw = item.value?.loras;
  if (!raw) return [];
  let arr: any = raw;
  if (typeof raw === "string") {
    try { arr = JSON.parse(raw); } catch { return []; }
  }
  return Array.isArray(arr) ? arr : [];
});
const lorasText = computed(() =>
  lorasList.value
    .map((l: any) => (typeof l === "object" && l ? `${l.name}${l.weight != null ? ":" + l.weight : ""}` : String(l)))
    .join("、 ") || "无"
);

// 平台专有参数（采样器/噪声调度/CFG重缩放等）：存于 item.extra JSON 字符串，无则空
const extraParams = computed<Array<{ k: string; label: string; v: any }>>(() => {
  const raw = item.value?.extra;
  if (!raw) return [];
  let obj: any = raw;
  if (typeof raw === "string") {
    try { obj = JSON.parse(raw); } catch { return []; }
  }
  if (!obj || typeof obj !== "object") return [];
  const labelMap: Record<string, string> = {
    sampler: "采样器",
    noise_schedule: "噪声调度",
    cfg_rescale: "CFG重缩放",
  };
  // scale 不单独显示：NAI 引导系数已填入顶部 cfg 列（「CFG」行）
  const order = ["sampler", "noise_schedule", "cfg_rescale"];
  const out: Array<{ k: string; label: string; v: any }> = [];
  for (const k of order) {
    if (obj[k] != null && obj[k] !== "") out.push({ k, label: labelMap[k] || k, v: obj[k] });
  }
  return out;
});

async function loadMain(sha: string) {
  mainSrc.value = "";
  try {
    // 元数据单独取（noimg=1：只回 meta，不生成大图 base64，避免大图被转码/缩小）
    try {
      const data = await apiGet("gallery/image", { sha, meta: 1, noimg: 1 });
      if (data && data.meta) item.value = { ...(item.value || {}), ...data.meta, sha: data.meta.sha256 || sha };
    } catch (e) { /* meta 获取失败不阻塞看图 */ }
    const meta = item.value;
    item.value = {
      ...item.value,
      prompt: meta?.prompt,
      prompt_raw: meta?.prompt_raw,
    };

    // 大图加载按模式区分：
    // - 独立服务：/img/{sha} 原图直链（自带 token，浏览器原生缓存，不缩放、不 base64）
    // - 内嵌页：AstrBot 的 page API 受登录鉴权保护，<img> 直链会 401，只能用 base64。
    //   故内嵌走 gallery/image?meta=1（后端返回原图 data_url），前端直接给 <img>。
    if (isStandaloneMode()) {
      mainSrc.value = standaloneImgUrl(sha);
    } else {
      try {
        const img = await apiGet("gallery/image", { sha, meta: 1 });
        if (img && img.data_url) mainSrc.value = img.data_url;
      } catch (e) { /* 加载失败不阻塞，mainSrc 保持空 */ }
    }
  } catch (e) {
    mainSrc.value = "";
  }
}

// ── 下载原图 ─────────────────────────────────────────────
// 独立服务：/img/{sha} 直链本身就是归档原图字节，直接拉取；
// 内嵌页：走 gallery/image?raw=1（后端原图 base64，不经 1600px 缩放/重编码）。
const downloading = ref(false);

function _extFromMime(mime: string): string {
  const m = (mime || "").split(";")[0].trim().toLowerCase();
  if (m === "image/png") return "png";
  if (m === "image/webp") return "webp";
  if (m === "image/gif") return "gif";
  if (m === "image/bmp") return "bmp";
  if (m === "image/avif") return "avif";
  return "jpg";
}

function _tsName(created?: number | string): string {
  let t: number;
  if (typeof created === "number") t = created < 1e12 ? created * 1000 : created;
  else t = Date.parse(String(created || ""));
  if (!Number.isFinite(t) || t <= 0) t = Date.now();
  const d = new Date(t);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
}

function _saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
}

async function onDownload() {
  const sha = fullSha.value || String(item.value?.sha256 || item.value?.sha || "");
  if (!sha || downloading.value) return;
  downloading.value = true;
  try {
    let blob: Blob;
    if (isStandaloneMode()) {
      const resp = await fetch(standaloneImgUrl(sha));
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      blob = await resp.blob();
    } else {
      const data = await apiGet("gallery/image", { sha, meta: 1, raw: 1 });
      const du: string = (data && data.data_url) || "";
      if (!du.startsWith("data:")) throw new Error("原图数据为空");
      const header = du.slice(0, du.indexOf(","));
      const mime = header.slice(5).split(";")[0] || "image/jpeg";
      const b64 = du.slice(du.indexOf(",") + 1);
      const bin = atob(b64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      blob = new Blob([bytes], { type: mime });
    }
    const filename = `anima_${_tsName(item.value?.created_at)}_${sha.slice(0, 8)}.${_extFromMime(blob.type)}`;
    _saveBlob(blob, filename);
  } catch (e) {
    message.error(`下载原图失败：${(e as Error)?.message || e}`);
  } finally {
    downloading.value = false;
  }
}

// 加载单张参考图，返回 { src, dim }（内嵌页带尺寸，独立模式仅直链）
async function fetchRef(rs: string): Promise<{ src: string; dim: string }> {
  try {
    // 独立模式：用直链 URL（拿不到 meta，尺寸标签留空）
    if (isStandaloneMode()) {
      return { src: standaloneImgUrl(rs, 900), dim: "" };
    }
    // 内嵌页：参考图展示尺寸较小，用更小的 size 进一步减小体积；
    // meta 里带参考图的图库记录（w/h），顺手存下来显示尺寸（v7.7.22）
    const data = await apiGet("gallery/image", { sha: rs, meta: 1, size: 900 });
    if (data && data.data_url) {
      const m = data.meta;
      return { src: data.data_url, dim: m && m.w && m.h ? `${m.w}×${m.h}` : "" };
    }
  } catch (e) {
    // 加载失败按空处理，不影响其它参考图
  }
  return { src: "", dim: "" };
}

async function loadRef(rs: string) {
  refSrc.value = "";
  refMeta.value = null;
  const got = await fetchRef(rs);
  refSrc.value = got.src;
  if (got.dim) {
    const [w, h] = got.dim.split("×");
    refMeta.value = { w: Number(w), h: Number(h) };
  }
}

// 图生图参考图 + 结果图并排；无参考图时纯单图。
// 主图与参考图并行加载，避免串行等待放大图加载时长。
watch(
  () => [props.show, props.sha, props.refSha] as const,
  async ([v, sha, rs]) => {
    if (!v || !sha) return;
    item.value = props.item || null;
    mainSrc.value = "";
    refSrc.value = "";
    refMeta.value = null;
    refSrcs.value = [];
    const tasks: Promise<void>[] = [loadMain(sha)];
    // v7.8.7：多参考图走批量；单参考图沿用原路径（refSrc/refMeta）
    const shas = refShaList(rs || (item.value && (item.value as any).ref_sha256s) || (item.value && item.value.ref_sha256));
    if (shas.length > 1) {
      tasks.push(
        Promise.all(shas.map((s) => fetchRef(s))).then((got) => {
          refSrcs.value = got;
        })
      );
    } else if (shas.length === 1) {
      tasks.push(loadRef(shas[0]));
    }
    await Promise.all(tasks);
  },
  { immediate: true }
);

function swapPair(index?: number) {
  // 点击参考图/结果图标签时可交换主次（参考图也可以作为主图查看）
  // v7.8.7：多参考图模式传 index，把第 index 张参考图换到主图位
  if (index != null && index >= 0 && index < refSrcs.value.length) {
    const m = mainSrc.value;
    mainSrc.value = refSrcs.value[index].src;
    refSrcs.value[index].src = m;
    // 尺寸跟着图走：主图尺寸与参考图尺寸对调
    const mw = Number(item.value?.w) || 0, mh = Number(item.value?.h) || 0;
    const rdim = refSrcs.value[index].dim;
    refSrcs.value[index].dim = mw && mh ? `${mw}×${mh}` : "";
    item.value = rdim ? { ...(item.value || {}), w: Number(rdim.split("×")[0]), h: Number(rdim.split("×")[1]) } : item.value;
    return;
  }
  const m = mainSrc.value;
  mainSrc.value = refSrc.value;
  refSrc.value = m;
  // 尺寸跟着图走（v7.7.22）：交换后两边的尺寸标签也对调，避免张冠李戴
  const rw = Number(refMeta.value?.w) || 0, rh = Number(refMeta.value?.h) || 0;
  const mw = Number(item.value?.w) || 0, mh = Number(item.value?.h) || 0;
  if (rw && rh && mw && mh) {
    refMeta.value = { ...(refMeta.value || {}), w: mw, h: mh };
    item.value = { ...(item.value || {}), w: rw, h: rh };
  } else {
    refMeta.value = null; // 一边缺尺寸就不显示，宁缺勿错
  }
}

// ---- 标签（展示 + 增删） ----
const newTag = ref("");
// 标签固定调色板：同一标签稳定映射到同一颜色，不同标签随机配色。
// 色板取中深饱和色，配白字保证对比度；返回 NTag 的 color 对象。
const TAG_COLORS = [
  "#7c4dff", "#0ea5e9", "#db2777", "#d97706", "#16a34a",
  "#9333ea", "#c026d3", "#0284c7", "#ea580c", "#059669",
  "#be123c", "#0d9488", "#4f46e5", "#b91c1c", "#2563eb",
];
function _tagHash(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h;
}
function tagColor(s: string) {
  return { color: TAG_COLORS[_tagHash(s) % TAG_COLORS.length], textColor: "#fff", borderColor: "transparent" };
}
async function _applyTags(tags: string[], action: "add" | "del") {
  const it = item.value;
  const sha = it?.sha || it?.sha256;
  if (!sha || !tags.length) return;
  try {
    await apiPost("gallery/tags", { sha, tags, action });
    // 本地同步 tags，并广播给图库列表刷新
    const cur = Array.isArray(it.tags) ? it.tags : [];
    it.tags = action === "add"
      ? Array.from(new Set([...cur, ...tags]))
      : cur.filter((t: string) => !tags.includes(t));
    window.dispatchEvent(new CustomEvent("anima:tags-updated", { detail: { sha, tags: it.tags } }));
    message.success(action === "add" ? "标签已添加" : "标签已删除");
  } catch (e: any) {
    message.error(e?.message || (action === "add" ? "添加标签失败" : "删除标签失败"));
  }
}
async function addTag() {
  const t = newTag.value.trim();
  if (!t) return;
  newTag.value = "";
  await _applyTags([t], "add");
}
async function removeTag(t: string) {
  await _applyTags([t], "del");
}

// ---- NSFW 模糊 ----
const isNsfw = computed(() => Boolean(item.value && item.value.nsfw));
// 结果图是否应模糊：
//  - 非 NSFW → 不模糊
//  - 单图 nsfw_blur=0 强制不模糊（覆盖全局）；=1 强制模糊（覆盖全局）
//  - nsfw_blur 未设置 → 跟随全局开关 blurGlobal（默认开）：开→模糊，关→不模糊
const mainBlurred = ref(false);
watch(
  () => [item.value?.nsfw, item.value?.nsfw_blur, props.blurGlobal] as const,
  () => {
    const it = item.value;
    if (!it || !it.nsfw) { mainBlurred.value = false; return; }
    if (it.nsfw_blur === 0) mainBlurred.value = false;
    else if (it.nsfw_blur === 1) mainBlurred.value = true;
    else mainBlurred.value = props.blurGlobal !== false;
  },
  { immediate: true }
);
const blurBtnLabel = computed(() => {
  // 反映当前临时模糊状态
  return mainBlurred.value ? "取消模糊" : "设为模糊";
});
function revealMain() {
  // 临时查看：仅取消本次查看的模糊，不写库（关闭再开后恢复）
  mainBlurred.value = false;
}
function onToggleBlur() {
  // 纯前端临时切换模糊/清晰，便于查看；不请求接口、不改数据库，关闭大图后恢复默认
  mainBlurred.value = !mainBlurred.value;
}

// ---- 单图 NSFW 检测 ----
const checking = ref(false);
function onCheckNsfw() {
  const it = item.value;
  const sha = it?.sha || it?.sha256;
  if (!sha || checking.value) return;
  checking.value = true;
  apiGet("gallery/check_nsfw", { sha })
    .then((res: any) => {
      it.nsfw = !!res?.nsfw;
      it.nsfw_score = res?.nsfw_score ?? null;
      it.nsfw_checked = true;
      message.success(res?.msg || "检测完成");
      // 通知图库列表等页面本地同步该图的 NSFW 状态（无需重新请求接口）
      const fullSha = it?.sha256 || sha;
      window.dispatchEvent(new CustomEvent("anima:nsfw-updated", {
        detail: { sha: fullSha, nsfw: !!res?.nsfw, nsfw_score: res?.nsfw_score ?? null },
      }));
    })
    .catch((e: any) => {
      if (isNsfwUnavailable(e)) showNsfwInstallDialog();
      else message.error(e.message || "检测失败");
    })
    .finally(() => { checking.value = false; });
}

// 人工标记/取消 NSFW（误判纠正，绕过自动检测模型）
const settingNsfw = ref(false);
function onSetNsfw(on: boolean) {
  const it = item.value;
  const sha = it?.sha || it?.sha256;
  if (!sha || settingNsfw.value) return;
  settingNsfw.value = true;
  apiPost("gallery/set_nsfw", { sha, on: on ? 1 : 0 })
    .then((res: any) => {
      it.nsfw = !!on;
      it.nsfw_checked = true;
      message.success(res?.msg || (on ? "已标记为 NSFW" : "已取消 NSFW"));
      // 通知图库列表等页面本地同步该图的 NSFW 状态（无需重新请求接口）
      const fullSha = it?.sha256 || sha;
      window.dispatchEvent(new CustomEvent("anima:nsfw-updated", {
        detail: { sha: fullSha, nsfw: !!on, nsfw_score: null },
      }));
    })
    .catch((e: any) => { message.error(e.message || "操作失败"); })
    .finally(() => { settingNsfw.value = false; });
}

function isNsfwUnavailable(e: any): boolean {
  const m = String(e?.message || "");
  return /NSFW 检测不可用|onnxruntime|opennsfw/.test(m);
}
function showNsfwInstallDialog() {
  dialog.warning({
    title: "NSFW 检测不可用",
    content: "NSFW 检测需要两个依赖库。请在 AstrBot 日志页右上角的「安装 pip 库」入口依次填入以下库名并安装，完成后重启插件：\n\n· onnxruntime\n· opennsfw-onnx",
    positiveText: "知道了",
    closable: true,
  });
}

function copySha() {
  const s = fullSha.value;
  if (!s) return;
  try {
    navigator.clipboard?.writeText(s);
    message.success("SHA 已复制");
  } catch {
    message.error("复制失败");
  }
}

// ---- 左右切换导航 ----
const canNav = computed(() => Array.isArray(props.images) && props.images.length > 1);
const navIndex = computed(() => props.index ?? 0);
const navTotal = computed(() => (Array.isArray(props.images) ? props.images.length : 0));
const navPrevDisabled = computed(() => !canNav.value || navIndex.value <= 0);
const navNextDisabled = computed(() => !canNav.value || navIndex.value >= navTotal.value - 1);
function onNav(delta: number) {
  if (!canNav.value) return;
  const ni = navIndex.value + delta;
  if (ni < 0 || ni >= navTotal.value) return;
  emit("nav", delta);
}
function onKeyNav(e: KeyboardEvent) {
  if (!props.show) return;
  const t = e.target as HTMLElement | null;
  if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable)) return;
  if (e.key === "Escape") { e.preventDefault(); if (showDetail.value) { showDetail.value = false; } else { onClose(); } return; }
  if (!canNav.value) return;
  if (e.key === "ArrowLeft") { e.preventDefault(); onNav(-1); }
  else if (e.key === "ArrowRight") { e.preventDefault(); onNav(1); }
}
onMounted(() => window.addEventListener("keydown", onKeyNav));
onUnmounted(() => window.removeEventListener("keydown", onKeyNav));

function onClose() {
  emit("update:show", false);
}

function onStar(it: any) { emit("star", it); }
function onDelete(it: any) { emit("delete", it); }
function onRestore(it: any) { emit("restore", it); }
function onPurge(it: any) { emit("purge", it); }
</script>

<style scoped>
.iviewer {
  position: fixed;
  inset: 0;
  z-index: 9999;
  background: rgba(8, 8, 12, 0.88);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: stretch;
}
.iv-close {
  position: fixed;
  top: 14px;
  right: 16px;
  z-index: 10;
  width: 40px;
  height: 40px;
  border: none;
  border-radius: 50%;
  background: rgba(0, 0, 0, 0.55);
  color: #fff;
  font-size: 1.3rem;
  line-height: 1;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.15s;
}
.iv-close:hover { background: rgba(0, 0, 0, 0.8); }
/* 左右切换箭头 + 计数器 */
.iv-nav {
  flex: 0 0 auto;
  align-self: center;
  width: 46px;
  height: 46px;
  border: none;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
  font-size: 2rem;
  line-height: 1;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.15s, opacity 0.15s;
  z-index: 5;
}
.iv-nav:hover:not(:disabled) { background: rgba(255, 255, 255, 0.28); }
.iv-nav:disabled { opacity: 0.25; cursor: not-allowed; }
.iv-counter {
  position: absolute;
  top: 18px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 10;
  font-size: 0.8rem;
  font-weight: 700;
  padding: 4px 14px;
  border-radius: 14px;
  background: rgba(0, 0, 0, 0.55);
  color: #fff;
  letter-spacing: 0.5px;
  pointer-events: none;
}
.iv-body {
  display: flex;
  width: 100%;
  height: 100%;
  overflow: hidden;
}
.iv-imgs {
  flex: 1 1 auto;
  display: flex;
  gap: 18px;
  align-items: center;
  justify-content: center;
  padding: 28px;
  min-width: 0;
}
.iv-fig {
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
  max-width: 100%;
}
.iv-cap {
  align-self: center;
  font-size: 0.74rem;
  font-weight: 700;
  padding: 3px 14px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.1);
  color: #cfd2dc;
  letter-spacing: 0.3px;
  cursor: pointer;
  user-select: none;
}
.iv-cap.ref { background: linear-gradient(135deg, #ffb3d1, #ff8fb3); color: #fff; }
.iv-imgwrap {
  background: #0c0d11;
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  border-radius: 10px;
  overflow: hidden;
}
.iv-imgwrap img {
  max-width: calc(100% - 40px);
  max-height: calc(100vh - 90px);
  width: auto;
  height: auto;
  display: block;
  object-fit: contain;
}
/* 图生图：结果图 + 参考图各占一半并排 */
.iv-imgs[data-pair="1"] .iv-fig { flex: 1 1 50%; min-width: 0; max-width: 50%; }
.iv-imgs[data-pair="1"] .iv-imgwrap { max-height: calc(100vh - 90px); }
.iv-imgs[data-pair="1"] .iv-imgwrap img { max-width: 100%; max-height: calc(100vh - 100px); }
/* 多张参考图：左侧参考图列可横向滚动，每张缩略图等宽；右侧结果图仍占约一半 */
.iv-refs {
  flex: 1 1 50%;
  max-width: 50%;
  min-width: 0;
  display: flex;
  gap: 12px;
  align-items: flex-start;
  overflow-x: auto;
  padding: 4px 2px 10px;
}
.iv-refs .iv-fig-ref { flex: 0 0 auto; width: clamp(120px, 16vw, 220px); }
.iv-refs .iv-imgwrap { width: 100%; max-height: calc(100vh - 190px); }
.iv-refs .iv-imgwrap img { max-width: 100%; max-height: calc(100vh - 200px); }
.iv-imgs[data-mref="1"] > .iv-fig:last-child { flex: 1 1 50%; max-width: 50%; }
.iv-loading {
  color: rgba(255, 255, 255, 0.6);
  padding: 40px;
  font-size: 13px;
}
/* 抽屉收起/展开把手：仅手机端（底部抽屉）显示；桌面侧栏隐藏 */
.iv-info-handle { display: none; }
.iv-info {
  width: 380px;
  flex: 0 0 380px;
  height: 100%;
  overflow-y: auto;
  padding: 16px 18px;
  border-left: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(20, 20, 28, 0.6);
  font-size: 0.82rem;
  line-height: 1.7;
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
}
.iv-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
  flex: 0 0 auto;
  padding-bottom: 10px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  margin-bottom: 8px;
}
.iv-star {
  padding: 4px 12px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid #ffd257;
  background: rgba(255, 210, 87, 0.15);
  color: #ffd257;
  transition: all 0.15s;
}
.iv-star:hover { background: rgba(255, 210, 87, 0.3); }
.iv-star.on { background: #ffd257; color: #1a1206; border-color: #ffd257; }
.iv-dl {
  padding: 4px 12px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid #6fd3a6;
  background: rgba(111, 211, 166, 0.15);
  color: #6fd3a6;
  transition: all 0.15s;
}
.iv-dl:hover { background: rgba(111, 211, 166, 0.3); }
.iv-dl:disabled { opacity: 0.5; cursor: default; }
/* NSFW */
.iv-nsfw-blur { filter: blur(20px) !important; transform: scale(1.05); }
.iv-nsfw-reveal {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  padding: 10px 22px;
  border: none;
  border-radius: 30px;
  background: rgba(0, 0, 0, 0.55);
  color: #fff;
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
  backdrop-filter: blur(4px);
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.4);
  z-index: 3;
}
.iv-nsfw-reveal:hover { background: rgba(0, 0, 0, 0.75); }
.iv-imgwrap { position: relative; }
.iv-blur {
  padding: 4px 12px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid #ff6b6b;
  background: rgba(255, 107, 107, 0.15);
  color: #ff6b6b;
  transition: all 0.15s;
}
.iv-blur:hover { background: rgba(255, 107, 107, 0.3); }
.iv-blur.on { background: #ff6b6b; color: #fff; border-color: #ff6b6b; }
.iv-check {
  margin-left: 8px;
  padding: 1px 10px;
  border-radius: 4px;
  font-size: 12px;
  cursor: pointer;
  border: 1px solid #8a8a8a;
  background: transparent;
  color: inherit;
  transition: all 0.15s;
}
.iv-check:hover { background: rgba(128, 128, 128, 0.15); }
.iv-check:disabled { opacity: 0.5; cursor: not-allowed; }
.iv-row-sha .v { display: flex; align-items: flex-start; min-width: 0; }
.iv-sha {
  font-family: var(--n-font-mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace);
  font-size: 11px;
  word-break: break-all;
  white-space: pre-wrap;
  color: #d3d3d3;
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 4px;
  background: rgba(128, 128, 128, 0.12);
  transition: background 0.15s;
}
.iv-sha:hover { background: rgba(128, 128, 128, 0.22); }
.iv-row {
  display: flex;
  gap: 8px;
  padding: 6px 0;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  flex: 0 0 auto;
}
.iv-row .k { flex: 0 0 64px; color: rgba(255, 255, 255, 0.5); }
.iv-row .v { flex: 1; color: #e6e6f0; word-break: break-word; white-space: pre-wrap; }
.iv-row-tags { align-items: flex-start; padding-top: 8px; }
.iv-tags { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.iv-tag {
  cursor: default;
  transition: transform 0.15s ease, box-shadow 0.15s ease, opacity 0.15s ease;
}
.iv-tag:hover {
  transform: translateY(-1px);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.35);
}
.iv-tag :deep(.n-tag__close) {
  opacity: 0.55;
  transition: opacity 0.15s ease, background 0.15s ease;
}
.iv-tag:hover :deep(.n-tag__close) { opacity: 1; }
.iv-tag :deep(.n-tag__close:hover) {
  background: rgba(255, 77, 79, 0.25);
  color: #ff6b6b !important;
}
.iv-tag-empty { color: rgba(255, 255, 255, 0.35); font-size: 12px; font-style: italic; }
.iv-tag-add { display: inline-flex; align-items: center; }
.iv-tag-add :deep(.n-input) {
  border-radius: 12px;
  transition: box-shadow 0.15s ease, border-color 0.15s ease;
}
.iv-tag-add :deep(.n-input:focus-within) {
  border-color: var(--primary-color, #7c4dff);
  box-shadow: 0 0 0 2px rgba(124, 77, 255, 0.18);
}
.iv-prompt { flex: 1 1 auto; min-height: 60px; align-items: stretch; }
.iv-prompt .v { overflow: auto; max-height: 100%; padding-right: 4px; }
/* 生成信息（触发词/提示词/负面词）：右侧面板固定高度、可滚动，不依赖弹窗 */
.iv-gen {
  flex: 0 0 auto;
  max-height: 280px;
  margin: 8px 0;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 10px;
  background: rgba(0, 0, 0, 0.18);
  overflow: auto;
  padding: 2px 0;
}
.iv-gen-sec { padding: 8px 12px; border-bottom: 1px solid rgba(255, 255, 255, 0.06); }
.iv-gen-sec:last-child { border-bottom: none; }
.iv-gen .gt {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.5);
  margin-bottom: 4px;
  font-weight: 700;
  letter-spacing: 0.3px;
}
.iv-gen .gv {
  font-size: 0.8rem;
  line-height: 1.6;
  color: #e6e6f0;
  white-space: pre-wrap;
  word-break: break-word;
}
/* 生成详情弹窗：独立 teleport 到 body，z-index 高于大图查看器(9999) */
.iv-detail-mask {
  position: fixed;
  inset: 0;
  z-index: 10001;
  background: rgba(8, 8, 12, 0.82);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}
.iv-detail-box {
  width: min(720px, 92vw);
  max-height: 86vh;
  display: flex;
  flex-direction: column;
  background: #16161e;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 14px;
  box-shadow: 0 12px 48px rgba(0, 0, 0, 0.5);
  overflow: hidden;
}
.iv-detail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  font-weight: 700;
  color: #fff;
  flex: 0 0 auto;
}
.iv-detail-close {
  width: 30px;
  height: 30px;
  border: none;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.1);
  color: #fff;
  font-size: 1.1rem;
  line-height: 1;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
}
.iv-detail-close:hover { background: rgba(255, 255, 255, 0.24); }
.iv-detail-body { overflow: auto; padding: 8px 16px 16px; }
.iv-detail-sec { padding: 10px 0; border-bottom: 1px solid rgba(255, 255, 255, 0.06); }
.iv-detail-sec:last-child { border-bottom: none; }
.iv-detail-sec .dt {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.5);
  margin-bottom: 6px;
  font-weight: 700;
}
.iv-detail-sec .dv {
  font-size: 0.86rem;
  line-height: 1.7;
  color: #e6e6f0;
  white-space: pre-wrap;
  word-break: break-word;
}
.iv-detail-btn {
  margin: 8px 0;
  padding: 7px 12px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid var(--primary-color, #7c4dff);
  background: rgba(124, 77, 255, 0.14);
  color: #cbb6ff;
  transition: all 0.15s;
  flex: 0 0 auto;
  text-align: left;
}
.iv-detail-btn:hover { background: rgba(124, 77, 255, 0.28); }
@media (max-width: 760px) {
  /* 移动端：图片全屏铺满，信息面板改为覆盖在图片上的底部抽屉（参考分享页大图），
     不挤压图片、可滚动、半透明毛玻璃，操作区加大点击区域。 */
  .iv-body {
    flex-direction: column;
    position: relative;
  }
  .iv-imgs {
    flex: 1 1 auto;
    width: 100%;
    height: 100%;
    padding: 14px 10px 0;
    align-items: center;
    /* 移动端禁用浏览器对手势的接管，避免横向滑动被当成返回手势 */
    touch-action: none;
  }
  .iv-imgwrap { width: 100%; height: 100%; }
  .iv-imgwrap img { max-width: 100%; max-height: 100%; }
  /* 图生图：移动端纵向堆叠，参考图在上、结果图在下，各占一半高度 */
  .iv-imgs[data-pair="1"] { flex-direction: column; gap: 10px; }
  .iv-imgs[data-pair="1"] .iv-fig { flex: 1 1 50%; min-width: 0; max-width: 100%; min-height: 0; }
  .iv-imgs[data-pair="1"] .iv-imgwrap { height: 100%; }
  .iv-imgs[data-pair="1"] .iv-imgwrap img { max-height: 100%; }
  /* 多参考图：移动端参考图列横向滚动、固定高度，结果图仍占一半 */
  .iv-imgs[data-mref="1"] > .iv-fig:last-child { flex: 1 1 50%; max-width: 100%; }
  .iv-refs { flex: 0 0 34%; max-width: 100%; width: 100%; height: 34%; overflow-x: auto; align-items: stretch; }
  .iv-refs .iv-fig-ref { width: clamp(110px, 34vw, 180px); }
  .iv-refs .iv-imgwrap { height: 100%; max-height: 100%; }
  .iv-refs .iv-imgwrap img { max-height: 100%; }

  /* 底部抽屉：绝对定位覆盖在图片下方，半透明毛玻璃；展开高度受限（≤46vh），默认收起只露把手 */
  .iv-info {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    width: 100%;
    flex: 0 0 auto;
    height: auto;
    max-height: 46vh;
    padding: 8px 16px 16px;
    border-left: none;
    border-top: 1px solid rgba(255, 255, 255, 0.12);
    background: rgba(18, 18, 24, 0.82);
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
    border-radius: 18px 18px 0 0;
    overflow-y: auto;
    -webkit-overflow-scrolling: touch;
  }
  /* 抽屉收起/展开：collapsed 时上移只露把手；桌面端不受影响（规则仅在手机端媒体查询内） */
  .iv-info {
    transition: transform 0.28s ease;
  }
  .iv-info.collapsed {
    transform: translateY(calc(100% - 52px));
  }
  /* 抽屉顶部把手：替代原纯装饰提示条，点击收起/展开抽屉。
     sticky 固定在抽屉顶部，内容滚动时始终可见可点 */
  .iv-info-handle {
    position: sticky;
    top: 0;
    z-index: 2;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 4px;
    width: 100%;
    min-height: 48px;
    padding: 4px 0 6px;
    background: rgba(18, 18, 24, 0.92);
    border: none;
    border-radius: 18px 18px 0 0;
    cursor: pointer;
    color: rgba(255, 255, 255, 0.9);
    touch-action: none; /* 把手区域接管触摸，用于下滑收起手势 */
  }
  .iv-info-handle-bar {
    width: 56px;
    height: 5px;
    border-radius: 3px;
    background: rgba(255, 255, 255, 0.5);
  }
  .iv-info-handle-label {
    font-size: 12px;
    line-height: 1;
    font-weight: 600;
  }
  /* 操作按钮加大点击区域，便于手指点按 */
  .iv-actions { gap: 8px; }
  .iv-actions :deep(.n-button),
  .iv-star,
  .iv-dl,
  .iv-blur,
  .iv-detail-btn {
    min-height: 38px;
  }
  .iv-detail-btn { width: 100%; margin: 10px 0 0; text-align: center; }
  /* 生成信息区在抽屉里收紧高度，避免抽屉过长 */
  .iv-gen { max-height: 200px; }
  /* 移动端关闭按钮略放大，更易点 */
  .iv-close { width: 44px; height: 44px; top: 12px; right: 12px; }
  /* 左右切换箭头改为绝对定位浮在图片两侧，避免随列布局错位堆叠 */
  .iv-nav {
    position: absolute;
    top: 50%;
    transform: translateY(-50%);
    z-index: 6;
  }
  .iv-nav-prev { left: 8px; }
  .iv-nav-next { right: 8px; }
}
</style>
