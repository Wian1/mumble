<script lang="ts">
  /** Section 6.3 step 6: tap to insert characters phone keyboards make hard to type. */
  interface Props {
    chars: readonly string[];
    onInsert: (char: string) => void;
  }
  let { chars, onInsert }: Props = $props();
  let upper = $state(false);
</script>

<div class="bar" role="toolbar" aria-label="Accented characters">
  <button
    type="button"
    class="shift"
    aria-pressed={upper}
    aria-label="Uppercase"
    onmousedown={(e) => e.preventDefault()}
    onclick={() => (upper = !upper)}>⇧</button
  >
  {#each chars as c (c)}
    {@const out = upper ? c.toUpperCase() : c}
    <!-- mousedown preventDefault keeps focus (and the caret) in the text field. -->
    <button type="button" onmousedown={(e) => e.preventDefault()} onclick={() => onInsert(out)}
      >{out}</button
    >
  {/each}
</div>

<style>
  .bar {
    display: flex;
    flex-wrap: wrap;
    gap: 0.25rem;
    margin: 0.5rem 0;
  }
  button {
    min-width: 2.25rem;
    min-height: 2.25rem;
    font-size: 1.1rem;
    border: 1px solid color-mix(in srgb, var(--fg) 25%, transparent);
    background: transparent;
    color: inherit;
    border-radius: 0.4rem;
    cursor: pointer;
  }
  .shift[aria-pressed='true'] {
    background: var(--accent);
    color: var(--bg);
  }
</style>
