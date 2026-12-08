<script lang="ts">
  import type { Item } from '@mumble/core';

  interface Props {
    item: Item;
    /** highlight: show the cloze word marked; gap: hide it; filled: show it marked as answer. */
    mode: 'highlight' | 'gap' | 'filled';
    language: string;
  }
  let { item, mode, language }: Props = $props();

  const before = $derived(item.sentence.slice(0, item.cloze_start));
  const target = $derived(item.sentence.slice(item.cloze_start, item.cloze_end));
  const after = $derived(item.sentence.slice(item.cloze_end));
</script>

<p class="sentence" lang={language}>
  {before}{#if mode === 'gap'}<span class="gap" aria-label="missing word"
      >{'\u2007'.repeat(Math.max(4, target.length))}</span
    >{:else}<mark class:filled={mode === 'filled'}>{target}</mark>{/if}{after}
</p>

<style>
  .sentence {
    font-size: 1.5rem;
    line-height: 1.5;
    margin: 0 0 0.5rem;
  }
  mark {
    background: color-mix(in srgb, var(--accent) 22%, transparent);
    color: inherit;
    border-radius: 0.25rem;
    padding: 0 0.15rem;
  }
  mark.filled {
    background: color-mix(in srgb, var(--accent) 40%, transparent);
  }
  .gap {
    display: inline-block;
    border-bottom: 2px solid var(--accent);
    margin: 0 0.1rem;
  }
</style>
