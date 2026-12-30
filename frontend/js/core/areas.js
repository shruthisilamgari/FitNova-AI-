/** The colour family of every kind of exercise and every library category. */
export const KIND_AREA = { strength: 'main', cardio: 'challenge', yoga: 'ai', flexibility: 'nutrition', mobility: 'move', dance: 'wellness', breathing: 'nutrition', meditation: 'ai' };
export const AREA = { chest: 'main', back: 'nutrition', shoulders: 'ai', biceps: 'challenge', triceps: 'wellness', legs: 'move', glutes: 'main', abs: 'nutrition', 'full-body': 'ai', cardio: 'challenge', yoga: 'wellness', stretching: 'move', calm: 'ai' };
export const areaOf = e => AREA[e.areas?.[0]] ?? KIND_AREA[e.kind];
