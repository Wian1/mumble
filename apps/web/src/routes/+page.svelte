<script lang="ts">
  import { resolve } from '$app/paths';
  import { onMount } from 'svelte';
  import { availableExercises, getLearner } from '$lib/app';
  import * as clock from '$lib/clock';
  import type { Learner } from '$lib/learner';

  let learner = $state.raw<Learner | null>(null);
  let error = $state('');
  let due = $state(0);
  let fresh = $state(0);
  let reviews = $state(0);
  let dev = $state(false);
  let offset = $state(0);
  let today = $state('');

  async function refresh() {
    if (!learner?.deck) return;
    const now = clock.now();
    const available = await availableExercises(learner.deck);
    const queue = learner.session(now, clock.dayStartOf(now), available);
    due = queue.filter((c) => c.kind !== 'new').length;
    fresh = queue.filter((c) => c.kind === 'new').length;
    reviews = await learner.reviewCount();
    offset = clock.offsetDays();
    today = now.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
  }

  onMount(async () => {
    dev = clock.devMode();
    try {
      learner = await getLearner();
      await refresh();
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  });

  async function shiftDays(days: number) {
    clock.setOffsetDays(days);
    await refresh();
  }
</script>

<svelte:head><title>Mumble</title></svelte:head>

<main>
  {#if error}
    <p class="error">Could not start: {error}</p>
  {:else if !learner}
    <p>Loading…</p>
  {:else if !learner.deck}
    <p>No deck installed yet. Connect to the internet once to download it.</p>
  {:else}
    <p class="deck">{learner.deck.name} · {learner.items.length} items</p>
    <div class="counts">
      <div><span class="n">{due}</span> due</div>
      <div><span class="n">{fresh}</span> new</div>
    </div>
    {#if due + fresh > 0}
      <a class="start" href={resolve('/session')}>Start session</a>
    {:else}
      <p>All done for now. Come back tomorrow.</p>
    {/if}
    <p class="meta">{reviews} reviews so far · <a href={resolve('/credits')}>Credits</a></p>
  {/if}

  {#if dev && learner}
    <section class="dev" aria-label="Developer tools">
      <h2>Dev clock</h2>
      <p>Simulated date: <strong>{today}</strong> (offset {offset} day{offset === 1 ? '' : 's'})</p>
      <div class="row">
        <button type="button" onclick={() => shiftDays(offset + 1)}>+1 day</button>
        <button type="button" onclick={() => shiftDays(0)}>Today</button>
      </div>
    </section>
  {/if}
</main>

<style>
  main {
    max-width: 40rem;
    margin: 0 auto;
    padding: 1.5rem 1rem;
  }
  .deck {
    opacity: 0.7;
  }
  .counts {
    display: flex;
    gap: 2rem;
    font-size: 1.1rem;
    margin: 1rem 0 1.5rem;
  }
  .n {
    display: block;
    font-size: 2.5rem;
    font-weight: 600;
    color: var(--accent);
  }
  .start {
    display: inline-block;
    background: var(--accent);
    color: var(--bg);
    padding: 0.9rem 1.8rem;
    border-radius: 0.6rem;
    text-decoration: none;
    font-size: 1.1rem;
  }
  .meta {
    opacity: 0.6;
    font-size: 0.9rem;
    margin-top: 2rem;
  }
  .error {
    color: #c0392b;
  }
  .dev {
    margin-top: 3rem;
    padding: 1rem;
    border: 1px dashed color-mix(in srgb, var(--fg) 30%, transparent);
    border-radius: 0.5rem;
    font-size: 0.9rem;
  }
  .dev h2 {
    font-size: 1rem;
    margin: 0 0 0.5rem;
  }
  .row {
    display: flex;
    gap: 0.5rem;
  }
</style>
