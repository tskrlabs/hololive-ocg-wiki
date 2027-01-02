<script setup lang="ts">
/** Everything printed on the card that does something, one block each. */
import type { Card } from "~/types/card";

const props = defineProps<{ card: Card }>();
const { t, locale } = useI18n();
const icon = useGameIcon();
const { enabled: showOriginal } = useShowOriginal();

interface Skill {
  key: string;
  kind: string;
  name?: string;
  original?: string;
  effect?: string;
  cost: string[];
  damage?: string;
  /** "+50 vs Red" */
  special?: string;
}

const skills = computed<Skill[]>(() => {
  const card = props.card;
  const original = card.original;
  const out: Skill[] = [];
  const put = (skill: Partial<Skill> & { key: string; kind: string }) => {
    if (skill.name || skill.effect) out.push({ cost: [], ...skill });
  };

  put({
    key: "stage",
    kind: t("fields.oshiStageSkill"),
    name: card.oshi_stage_skill?.name,
    original: original?.oshi_stage_skill_name,
    effect: card.oshi_stage_skill?.effect,
  });
  put({
    key: "oshi",
    kind: t("fields.oshiSkill"),
    name: card.oshi_skill?.name,
    original: original?.oshi_skill_name,
    effect: card.oshi_skill?.effect,
  });
  put({
    key: "sp",
    kind: t("fields.spOshiSkill"),
    name: card.sp_oshi_skill?.name,
    original: original?.sp_oshi_skill_name,
    effect: card.sp_oshi_skill?.effect,
  });
  if (card.keyword) {
    put({
      key: "keyword",
      kind: t(`keywordType.${card.keyword.type_code}`),
      name: card.keyword.name,
      original: original?.keyword_name,
      effect: card.keyword.effect,
    });
  }
  (card.arts ?? []).forEach((art, i) => {
    const special = (art.special_targets ?? [])
      .map((target, n) =>
        t("card.special", { amount: art.special_values?.[n] ?? 50, color: t(`colors.${target}`) }),
      )
      .join(", ");
    put({
      key: `art-${i}`,
      kind: t("fields.arts"),
      name: art.name,
      original: original?.art_names?.[i],
      effect: art.effect,
      cost: art.cost_types ?? [],
      damage: art.damage == null ? undefined : `${art.damage}${art.is_plus ? "+" : ""}`,
      special: special || undefined,
    });
  });
  put({ key: "ability", kind: t("fields.ability"), effect: card.ability_text });
  put({ key: "extra", kind: t("fields.extra"), effect: card.extra });
  return out;
});

const costText = (cost: string[]) => cost.map((code) => t(`colors.${code}`)).join(", ");
const shownOriginal = (skill: Skill) =>
  showOriginal.value && locale.value !== "ja" && skill.original !== skill.name
    ? skill.original
    : undefined;
/** The whole block as text, for a chat message. */
const blockText = (skill: Skill) =>
  [
    skill.name,
    shownOriginal(skill),
    [costText(skill.cost), skill.damage, skill.special].filter(Boolean).join(" · "),
    skill.effect,
  ]
    .filter(Boolean)
    .join("\n");
</script>

<template>
  <div class="mt-2.5 grid gap-2.5">
    <section v-for="skill in skills" :key="skill.key" class="skill" :data-skill="skill.key">
      <header>
        <span v-if="skill.cost.length" class="inline-flex" :title="costText(skill.cost)">
          <img
            v-for="(code, i) in skill.cost"
            :key="i"
            :src="icon.artCost(code)"
            width="24"
            height="24"
            alt=""
          />
          <span class="sr-only">{{ costText(skill.cost) }}</span>
        </span>
        <span v-else class="kind">{{ skill.kind }}</span>
        <span v-if="skill.damage" class="damage">
          <span v-if="skill.special" class="special">{{ skill.special }}</span>
          <CopyText :text="skill.damage" tag="b" />
        </span>
        <CopyButton
          :text="blockText(skill)"
          :label="skill.name ?? skill.kind"
          :class="{ 'ml-auto': !skill.damage }"
        />
      </header>
      <h3 v-if="skill.name" class="skill-name"><CopyText :text="skill.name" /></h3>
      <p v-if="shownOriginal(skill)" lang="ja" class="text-sm text-muted-foreground">
        <CopyText :text="shownOriginal(skill)!" />
      </p>
      <CopyText
        v-if="skill.effect"
        tag="p"
        :text="skill.effect"
        class="mt-1.5 whitespace-pre-line"
      />
    </section>
  </div>
</template>

<style scoped>
.skill {
  padding: 12px 18px 14px;
  border-radius: 16px;
  background: var(--card);
}
.skill > header {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  margin-right: -10px;
}
.kind {
  color: var(--muted-foreground);
  font-size: 13px;
  font-weight: 700;
}
.skill-name {
  font-size: 19px;
  font-weight: 800;
  font-stretch: 106%;
  line-height: 1.3;
}
.damage {
  margin-left: auto;
  text-align: right;
}
.damage :deep(b) {
  margin-left: 10px;
  font-size: 25px;
  font-weight: 900;
  font-stretch: 115%;
}
.special {
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
}
</style>
