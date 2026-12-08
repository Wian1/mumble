<script lang="ts">
  import { resolve } from '$app/paths';
  import {
    cardFor,
    dueWithinSession,
    type ExerciseType,
    requeue,
    type SessionCard,
  } from '@mumble/core';
  import { onMount } from 'svelte';
  import { availableExercises, getLearner } from '$lib/app';
  import { clipUrl, prefetch } from '$lib/audio';
  import * as clock from '$lib/clock';
  import Exercise from '$lib/components/Exercise.svelte';
  import type { Answer, Learner } from '$lib/learner';

  let learner = $state.raw<Learner | null>(null);
  let available = $state.raw<ReadonlySet<ExerciseType>>(new Set());
  let queue = $state.raw<SessionCard[]>([]);
  let shown = $state(0);
  let planned = $state(0);
  let finished = $state(false);
  let saving = $state(false);
  let error = $state('');
  const responseTimes: number[] = [];

  const card = $derived(queue[0]);
  const item = $derived(card ? learner?.itemById.get(card.item_id) : undefined);

  onMount(async () => {
    try {
      learner = await getLearner();
      if (!learner.deck) throw new Error('no deck installed');
      available = await availableExercises(learner.deck);
      const now = clock.now();
      queue = learner.session(now, clock.dayStartOf(now), available);
      planned = queue.length;
      // Warm the audio cache for this session's cards (they stay playable if we go offline).
      const base = learner.deck.audio_base;
      const items = learner.itemById;
      prefetch(
        queue
          .map((c) => clipUrl(base, items.get(c.item_id)?.audio_ref ?? null))
          .filter((u): u is string => u !== null),
      );
      if (queue.length === 0) finished = true;
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  });

  async function onDone(answer: Answer) {
    if (!learner || !card || saving) return;
    saving = true;
    try {
      const now = clock.now();
      // Persisted before anything else changes: a reload right after loses nothing.
      const state = await learner.record(card, answer, now);
      responseTimes.push(answer.responseMs);
      let rest = queue.slice(1);
      const track = state[card.track];
      if (track && dueWithinSession(track, now, learner.settings)) {
        const again = cardFor(track, 'review', available);
        if (again) rest = requeue(rest, again, learner.settings);
      }
      shown += 1;
      queue = rest;
      if (rest.length === 0) await end();
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      saving = false;
    }
  }

  async function end() {
    if (!learner || finished) return;
    await learner.endSession(responseTimes, clock.now());
    responseTimes.length = 0;
    finished = true;
  }
</script>

<svelte:head><title>Session · Mumble</title></svelte:head>

<main>
  {#if error}
    <p class="error">Something went wrong: {error}</p>
    <a href={resolve('/')}>Back</a>
  {:else if finished}
    <h1>Session complete</h1>
    <p>{shown} review{shown === 1 ? '' : 's'} done.</p>
    <a class="home" href={resolve('/')}>Home</a>
  {:else if learner && card && item}
    <div class="top">
      <progress max={Math.max(planned, shown + queue.length)} value={shown}></progress>
      <button type="button" class="end" onclick={end}>End</button>
    </div>
    {#key `${shown}:${card.item_id}:${card.track}`}
      <Exercise
        {card}
        {item}
        items={learner.items}
        settings={learner.settings}
        language={learner.deck?.language ?? 'fr'}
        seed={`${card.item_id}:${card.track}:${shown}`}
        audioUrl={clipUrl(learner.deck?.audio_base, item.audio_ref)}
        audible={available.has('listen_mc')}
        {onDone}
      />
    {/key}
  {:else}
    <p>Loading…</p>
  {/if}
</main>

<style>
  main {
    max-width: 40rem;
    margin: 0 auto;
    padding: 1rem;
  }
  .top {
    display: flex;
    align-items: center;
    gap: 1rem;
    margin-bottom: 1.5rem;
  }
  progress {
    flex: 1;
    accent-color: var(--accent);
  }
  .end {
    background: transparent;
    border: none;
    color: inherit;
    opacity: 0.6;
    cursor: pointer;
  }
  .home {
    color: var(--accent);
  }
  .error {
    color: #c0392b;
  }
</style>
