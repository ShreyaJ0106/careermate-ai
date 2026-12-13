const ROADMAP_CACHE_KEY = "careermate_offline_roadmap";
const FLASHCARDS_CACHE_KEY = "careermate_offline_flashcards";
const FLASHCARD_QUEUE_KEY = "careermate_offline_flashcard_queue";

export function saveOfflineRoadmap(roadmap) {
  if (!roadmap) return;
  try {
    localStorage.setItem(ROADMAP_CACHE_KEY, JSON.stringify(roadmap));
  } catch {
    // Ignore storage quota errors
  }
}

export function loadOfflineRoadmap() {
  try {
    const raw = localStorage.getItem(ROADMAP_CACHE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function saveOfflineFlashcards(deck) {
  if (!deck) return;
  try {
    localStorage.setItem(FLASHCARDS_CACHE_KEY, JSON.stringify(deck));
  } catch {
    // Ignore storage quota errors
  }
}

export function loadOfflineFlashcards() {
  try {
    const raw = localStorage.getItem(FLASHCARDS_CACHE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function queueOfflineFlashcardReview(cardId, rating) {
  try {
    const raw = localStorage.getItem(FLASHCARD_QUEUE_KEY);
    const queue = raw ? JSON.parse(raw) : [];
    queue.push({ cardId, rating, queuedAt: new Date().toISOString() });
    localStorage.setItem(FLASHCARD_QUEUE_KEY, JSON.stringify(queue));
  } catch {
    // Ignore storage quota errors
  }
}

export async function flushOfflineFlashcardReviews(reviewFn) {
  let queue = [];
  try {
    const raw = localStorage.getItem(FLASHCARD_QUEUE_KEY);
    queue = raw ? JSON.parse(raw) : [];
  } catch {
    return 0;
  }
  if (!queue.length) return 0;

  let flushed = 0;
  const remaining = [];
  for (const item of queue) {
    try {
      await reviewFn(item.cardId, item.rating);
      flushed += 1;
    } catch {
      remaining.push(item);
    }
  }
  localStorage.setItem(FLASHCARD_QUEUE_KEY, JSON.stringify(remaining));
  return flushed;
}
