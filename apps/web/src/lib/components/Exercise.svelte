<script lang="ts">
  /**
   * One review: R1 mc_meaning, R2 listen_mc, P1 cloze_bank, P2 cloze_typed (Section 6.1).
   * All grading goes through @mumble/core; this component only collects the answer and shows
   * feedback. Mount it with {#key} per card so timing restarts.
   */
  import {
    gradeChoice,
    gradeTyped,
    type Item,
    languagePack,
    type SessionCard,
    type Settings,
    translationChoice,
    type TypedGrade,
    wordBank,
  } from '@mumble/core';
  import { onDestroy, onMount } from 'svelte';
  import { playSentence, stop } from '$lib/audio';
  import type { Answer } from '$lib/learner';
  import AccentBar from './AccentBar.svelte';
  import Sentence from './Sentence.svelte';

  interface Props {
    card: SessionCard;
    item: Item;
    items: readonly Item[];
    settings: Settings;
    language: string;
    seed: string;
    /** The item's clip (ADR 0008), or null to use speech synthesis. */
    audioUrl: string | null;
    /** True if this device can play the sentence at all (a clip or a voice). */
    audible: boolean;
    onDone: (answer: Answer) => void;
  }
  let { card, item, items, settings, language, seed, audioUrl, audible, onDone }: Props = $props();

  const pack = $derived(languagePack(language));
  const kind = $derived(card.exercise_type);
  const isChoice = $derived(kind !== 'cloze_typed');
  const choice = $derived(
    kind === 'cloze_bank' ? wordBank(item, items, seed) : translationChoice(item, items, seed),
  );

  let started = performance.now();
  let phase = $state<'answer' | 'feedback'>('answer');
  let picked = $state<number | null>(null);
  let typed = $state('');
  let typedGrade = $state<TypedGrade | null>(null);
  let answer = $state<Answer | null>(null);
  let input: HTMLInputElement | undefined = $state();
  let continueButton: HTMLButtonElement | undefined = $state();

  const say = (rate = 1) => void playSentence(audioUrl, item.sentence, pack.speechLang, rate);

  onMount(() => {
    started = performance.now();
    if (kind === 'listen_mc' && audible) say();
    input?.focus();
  });
  onDestroy(stop);

  function finish(a: Answer) {
    answer = a;
    phase = 'feedback';
    queueMicrotask(() => continueButton?.focus());
  }

  function pick(index: number) {
    if (phase !== 'answer') return;
    picked = index;
    const elapsed = performance.now() - started;
    const correct = index === choice.correct;
    finish({
      rating: gradeChoice(correct, elapsed, settings),
      responseMs: elapsed,
      answerText: choice.options[index] ?? null,
      gradeSource: 'auto',
    });
    if (kind !== 'listen_mc' && audible) say();
  }

  function submitTyped(e: SubmitEvent) {
    e.preventDefault();
    if (phase !== 'answer' || typed.trim() === '') return;
    const elapsed = performance.now() - started;
    typedGrade = gradeTyped('cloze_typed', item.cloze_target, typed, elapsed, settings);
    finish({
      rating: typedGrade.rating,
      responseMs: elapsed,
      answerText: typed,
      gradeSource: 'auto',
    });
    if (audible) say();
  }

  function insert(char: string) {
    if (!input) return;
    const start = input.selectionStart ?? typed.length;
    const end = input.selectionEnd ?? typed.length;
    typed = typed.slice(0, start) + char + typed.slice(end);
    queueMicrotask(() => {
      input?.setSelectionRange(start + char.length, start + char.length);
      input?.focus();
    });
  }

  function onKey(e: KeyboardEvent) {
    if (phase === 'answer' && isChoice && /^[1-9]$/.test(e.key)) {
      const n = Number(e.key) - 1;
      if (n < choice.options.length) pick(n);
    }
  }

  const verdict = $derived.by(() => {
    if (!answer) return '';
    if (answer.rating === 1) return 'Not quite';
    if (typedGrade?.outcome === 'diacritic') return 'Right word, check the accents';
    if (answer.rating === 2) return 'Correct, but slow';
    return 'Correct';
  });
</script>

<svelte:window onkeydown={onKey} />

<section class="exercise" data-exercise={kind}>
  {#if kind === 'mc_meaning'}
    <p class="instruction">What does this mean?</p>
    <Sentence {item} mode="highlight" {language} />
    {#if audible}<button type="button" class="audio" onclick={() => say()}>▶ Listen</button>{/if}
  {:else if kind === 'listen_mc'}
    <p class="instruction">Listen. What does it mean?</p>
    <div class="audio-row">
      <button type="button" class="audio big" onclick={() => say()}>▶ Play</button>
      <button type="button" class="audio" onclick={() => say(0.75)}>0.75×</button>
    </div>
    {#if phase === 'feedback'}<Sentence {item} mode="highlight" {language} />{/if}
  {:else}
    <p class="instruction">
      {kind === 'cloze_bank' ? 'Choose the missing word' : 'Type the missing word'}
    </p>
    <Sentence {item} mode={phase === 'feedback' ? 'filled' : 'gap'} {language} />
    <p class="translation">{item.translation}</p>
  {/if}

  {#if isChoice}
    <ol class="choices" lang={kind === 'cloze_bank' ? language : 'en'}>
      {#each choice.options as option, n (option)}
        <li>
          <button
            type="button"
            disabled={phase !== 'answer'}
            class:right={phase === 'feedback' && n === choice.correct}
            class:wrong={phase === 'feedback' && n === picked && n !== choice.correct}
            onclick={() => pick(n)}><span class="key">{n + 1}</span> {option}</button
          >
        </li>
      {/each}
    </ol>
  {:else}
    <form onsubmit={submitTyped}>
      <input
        bind:this={input}
        bind:value={typed}
        lang={language}
        disabled={phase !== 'answer'}
        autocomplete="off"
        autocapitalize="off"
        spellcheck="false"
        aria-label="Missing word"
      />
      {#if phase === 'answer'}
        <AccentBar chars={pack.accentBar} onInsert={insert} />
        <button type="submit" class="primary">Check</button>
      {/if}
    </form>
  {/if}

  {#if phase === 'feedback' && answer}
    <div class="feedback" class:ok={answer.rating > 1} role="status">
      <strong>{verdict}</strong>
      {#if typedGrade && typedGrade.outcome !== 'exact'}
        <p>
          Answer: <span lang={language}>{item.cloze_target}</span>
          {#if typed}· You typed: <span lang={language}>{typed}</span>{/if}
        </p>
      {/if}
      {#if kind !== 'cloze_bank' && kind !== 'cloze_typed'}
        <p class="translation">{item.translation}</p>
      {/if}
      <button
        type="button"
        class="primary"
        bind:this={continueButton}
        onclick={() => answer && onDone(answer)}>Continue</button
      >
    </div>
  {/if}
</section>

<style>
  .exercise {
    display: grid;
    gap: 0.75rem;
  }
  .instruction {
    margin: 0;
    opacity: 0.7;
    font-size: 0.95rem;
  }
  .translation {
    margin: 0;
    opacity: 0.8;
  }
  .choices {
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 0.5rem;
  }
  .choices button {
    width: 100%;
    text-align: left;
    padding: 0.75rem 1rem;
    font-size: 1.05rem;
    border-radius: 0.6rem;
    border: 1px solid color-mix(in srgb, var(--fg) 20%, transparent);
    background: transparent;
    color: inherit;
    cursor: pointer;
  }
  .choices button:disabled {
    cursor: default;
  }
  .choices .right {
    border-color: #2e8b57;
    background: color-mix(in srgb, #2e8b57 18%, transparent);
  }
  .choices .wrong {
    border-color: #c0392b;
    background: color-mix(in srgb, #c0392b 15%, transparent);
  }
  .key {
    display: inline-block;
    width: 1.4rem;
    opacity: 0.5;
    font-size: 0.85rem;
  }
  input {
    width: 100%;
    box-sizing: border-box;
    font-size: 1.3rem;
    padding: 0.6rem 0.8rem;
    border-radius: 0.5rem;
    border: 1px solid color-mix(in srgb, var(--fg) 30%, transparent);
    background: transparent;
    color: inherit;
  }
  .audio-row {
    display: flex;
    gap: 0.5rem;
  }
  .audio {
    justify-self: start;
    border: 1px solid var(--accent);
    color: var(--accent);
    background: transparent;
    border-radius: 2rem;
    padding: 0.4rem 1rem;
    cursor: pointer;
  }
  .audio.big {
    font-size: 1.2rem;
    padding: 0.8rem 1.6rem;
  }
  .primary {
    justify-self: start;
    background: var(--accent);
    color: var(--bg);
    border: none;
    border-radius: 0.5rem;
    padding: 0.7rem 1.4rem;
    font-size: 1rem;
    cursor: pointer;
  }
  .feedback {
    border-left: 4px solid #c0392b;
    padding: 0.5rem 1rem;
    display: grid;
    gap: 0.5rem;
  }
  .feedback.ok {
    border-left-color: #2e8b57;
  }
  .feedback p {
    margin: 0;
  }
</style>
