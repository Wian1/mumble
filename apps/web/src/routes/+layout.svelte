<script lang="ts">
  import { useRegisterSW } from 'virtual:pwa-register/svelte';

  let { children } = $props();

  useRegisterSW({ immediate: true });
</script>

{@render children()}

<style>
  :global(:root) {
    --bg: #f7f5f0;
    --fg: #1f2421;
    --accent: #2f5d50;
    color-scheme: light dark;
  }
  @media (prefers-color-scheme: dark) {
    :global(:root) {
      --bg: #161a18;
      --fg: #e8ebe9;
      --accent: #7fb8a6;
    }
  }
  :global(body) {
    margin: 0;
    background: var(--bg);
    color: var(--fg);
    font-family: system-ui, sans-serif;
  }
</style>
