/** Choice lists shared by onboarding, the profile page and settings, so each is described once. */
import { html, live } from './dom.js';
import { t, day, addDays, num } from './i18n.js';
import { state, cat, cats } from './store.js';
import { choices, words, stepper, field, toggle } from './ui.js';

const PLACE_ICON = { gym: ['gym', 'main'], home: ['home', 'wellness'], outdoor: ['tree', 'move'] };
const STYLE_ICON = { yoga: ['lotus', 'ai'], meditation: ['smile', 'wellness'], strength: ['dumbbell', 'main'], flexibility: ['pose', 'nutrition'], mobility: ['refresh', 'move'], dance: ['sound', 'challenge'], cardio: ['flame', 'main'] };
const GOAL_ICON = { strength: ['dumbbell', 'main'], stamina: ['bolt', 'challenge'], flexibility: ['pose', 'nutrition'], mobility: ['refresh', 'move'], performance: ['trophy', 'challenge'], habits: ['calendar', 'nutrition'], wellness: ['heart', 'wellness'], stress: ['lotus', 'ai'], weight: ['target', 'move'], fun: ['smile', 'challenge'], skills: ['star', 'ai'], sport: ['ball', 'move'], energy: ['bolt', 'main'], sleep: ['moon', 'nutrition'], calm: ['lotus', 'wellness'], food: ['bowl', 'move'] };
const DIET_ICON = { vegetarian: ['leaf', 'move'], 'non-vegetarian': ['bowl', 'main'], vegan: ['lotus', 'ai'] };
const HEAVY = ['barbell', 'machines', 'bench'];  // never offered to children
const LEVEL_TEXT = { beginner: 'New to this, or coming back', intermediate: 'I move most weeks', experienced: 'I know the main movements well' };
const list = (group, icons) => cats(group).map(k => [k, cat(group, k), ...(icons?.[k] ?? [])]);
const block = (label, control, hint) => { control.setAttribute('role', 'group'); control.setAttribute('aria-label', label); return html`<div class="field"><span class="label">${label}</span>${hint ? html`<span class="hint">${hint}</span>` : ''}${control}</div>`; };
/** v holds the values being edited; set(key, value) records a change. */
export function pieces(v, set) {
  const many = (key, group, icons, style = 'chips') => choices({ options: list(group, icons), value: v[key], multi: true, style, onChange: x => set(key, x) });
  const one = (key, options, style = 'chips') => choices({ options, value: v[key], style, onChange: x => set(key, x) });
  const goals = Object.keys(state.me?.goals ?? {});
  /** Feet and inches, stored as centimetres. */
  const feet = () => {
    let inches = v.height_cm ? Math.round(v.height_cm / 2.54) : 0;
    const part = (label, name, value, to) => field({ label, name, type: 'number', inputmode: 'numeric', min: 0, max: name === 'height_cm' ? 8 : 11, value: inches ? value : '', oninput: e => { inches = to(+e.target.value || 0); set('height_cm', inches ? +(inches * 2.54).toFixed(1) : null); } });
    return html`<div class="row nowrap top">${part(t('Height, feet'), 'height_cm', Math.floor(inches / 12), n => n * 12 + inches % 12)}${part(t('Inches'), 'inches', inches % 12, n => Math.floor(inches / 12) * 12 + Math.min(11, n))}</div>`;
  };
  return {
    places: () => block(t('Where do you like to move?'), many('environments', 'places', PLACE_ICON, 'pick'), t('Choose one, or several for a mix.')),
    homeStyles: () => block(t('What do you enjoy at home?'), many('home_styles', 'home_styles', STYLE_ICON, 'pick')),
    goals: () => block(t('What matters to you now?'), choices({ options: goals.map(k => [k, t(state.me.goals[k]), ...(GOAL_ICON[k] ?? ['star', 'main'])]), value: v.goals, multi: true, style: 'pick', onChange: x => set('goals', x) }), t('Pick up to three to keep things focused.')),
    level: () => block(t('Your experience'), one('level', cats('levels').map(k => [k, html`<span>${cat('levels', k)}<br><span class="small muted">${t(LEVEL_TEXT[k])}</span></span>`]), 'pick')),
    days: () => block(t('Which days suit you?'), choices({ options: Array.from({ length: 7 }, (_, n) => [n, day(addDays('2026-01-05', n), { weekday: 'short' })]), value: v.days, multi: true, onChange: x => set('days', x.sort()) })),
    minutes: () => block(t('Minutes for a session'), stepper({ value: v.minutes, min: 10, max: 90, step: 5, show: n => t('{m} min', { m: num(n) }), onChange: x => set('minutes', x), label: t('Minutes for a session') })),
    equipment: () => block(t('Equipment you can use'), choices({ options: list('equipment').filter(([k]) => !(state.me?.age < 13 && HEAVY.includes(k))), value: v.equipment, multi: true, onChange: x => set('equipment', x) }), t('Leave empty if you have none.')),
    activities: () => block(t('Activities you enjoy'), many('activities', 'activities')),
    intensity: () => block(t('How lively should it feel?'), one('intensity', list('intensities'))),
    programme: () => block(t('Programme length'), one('programme_months', [[3, html`<span>${t('3 months')}<br><span class="small muted">${t('Learn, build, then refresh')}</span></span>`, 'leaf', 'move'], [6, html`<span>${t('6 months')}<br><span class="small muted">${t('A longer build with more variety')}</span></span>`, 'tree', 'ai']], 'pick')),
    diet: () => block(t('How do you eat?'), one('diet', list('diets', DIET_ICON), 'pick')),
    allergies: () => block(t('Allergies'), many('allergies', 'allergens'), t('Recipes with these are always left out.')),
    intolerances: () => block(t('Intolerances'), many('intolerances', 'intolerances')),
    dislikes: () => words({ label: t('Foods you do not like'), value: v.dislikes, placeholder: t('For example: mushroom, brinjal'), hint: t('Press Enter after each one.'), onChange: x => set('dislikes', x) }),
    cuisines: () => block(t('Favourite cuisines'), many('cuisines', 'cuisines')),
    budget: () => block(t('Food budget'), one('budget', list('budgets'))),
    pantry: () => words({ label: t('Ingredients you usually have'), value: v.pantry, placeholder: t('For example: rice, moong dal, curd'), hint: t('Plans use these first.'), onChange: x => set('pantry', x) }),
    cookTime: () => block(t('Longest cooking time'), stepper({ value: v.max_cook_minutes, min: 10, max: 180, step: 5, show: n => t('{m} min', { m: num(n) }), onChange: x => set('max_cook_minutes', x), label: t('Longest cooking time') })),
    steps: () => toggle(t('Track steps'), !!v.track_steps, x => set('track_steps', x), t('Optional. You can add steps yourself.')),
    about: () => { const box = live(() => html`<div class="stack" style="--g:22px"><div class="grid" style="--min:200px">${field({ label: t('Your name'), name: 'full_name', value: v.full_name, maxlength: 120, oninput: e => set('full_name', e.target.value.trim()) })}${field({ label: t('Gender (optional)'), name: 'gender', value: v.gender ?? '', maxlength: 40, hint: t('In your own words, or leave empty.'), oninput: e => set('gender', e.target.value.trim() || null) })}
      ${v.units === 'imperial' ? feet() : field({ label: t('Height in cm (optional)'), name: 'height_cm', type: 'number', inputmode: 'decimal', min: 80, max: 250, step: 'any', value: v.height_cm ?? '', oninput: e => set('height_cm', e.target.value ? +e.target.value : null) })}
      ${state.me?.is_minor ? '' : field({ label: v.units === 'imperial' ? t('Weight in lb (optional)') : t('Weight in kg (optional)'), name: 'weight_kg', type: 'number', inputmode: 'decimal', step: 'any', value: v.weight_kg == null ? '' : v.units === 'imperial' ? Math.round(v.weight_kg * 22.0462) / 10 : v.weight_kg, hint: t('Only you see this. Plans work without it.'), oninput: e => set('weight_kg', e.target.value ? +(e.target.value / (v.units === 'imperial' ? 2.20462 : 1)).toFixed(2) : null) })}</div>
      <div class="field"><span class="label">${t('Units')}</span>${choices({ options: [['metric', t('Metric (cm, kg, ml)')], ['imperial', t('Imperial (ft, lb, fl oz)')]], value: v.units, onChange: u => { set('units', u); box.update(); } })}</div></div>`); return box; },
  };
}
