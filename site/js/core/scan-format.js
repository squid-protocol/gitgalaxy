/**
 * SCAN FORMAT: turns any engine output into the one shape the viewer draws.
 *
 * The engine adds, drops and reorders metrics between versions. Everything here therefore looks a
 * metric up by NAME, never by position: a fixed position once painted Hardcoded Secrets with the
 * Tabs vs Spaces colors.
 */

/** Metric name -> the color mode the shader draws it in. */
export const METRIC_MODES = {
    cognitive_load: 1, safety_score: 2, tech_debt: 3, verification: 4, api_exposure: 5, concurrency: 6,
    state_flux: 7, dead_code: 8, graveyard: 8, spec_match: 9, stability: 10, churn: 11, documentation: 12,
    civil_war: 13, tabs_vs_spaces: 13, obscured_payload: 15, logic_bomb: 16, injection_surface: 17,
    memory_corruption: 18, secrets_risk: 19
};
export const LANGUAGE_MODE = 14;
export const ARCHITECTURE_MODE = 21;

/** "Not measured": drawn grey and labelled UNSCANNED. */
const UNSCANNED = -10;

/** The function records of file i. Offsets hold a leading 0, so file i runs from offsets[i] to offsets[i + 1]. */
export function functionRange(galaxy, i) {
    const offsets = galaxy.satellite_offsets;
    if (offsets.length > galaxy.names.length) return [offsets[i], offsets[i + 1]];
    return [i === 0 ? 0 : offsets[i - 1], offsets[i]]; // files written before the leading 0
}

/** Values stored per function. The schema can list a column the flat data does not carry. */
export function functionStride(raw) {
    const { satellite_data_flat: flat, satellite_offsets: offsets } = raw.galaxy;
    const total = offsets?.length ? offsets[offsets.length - 1] : 0;
    return total ? flat.length / total : 10;
}

/** Normalizes a scan in place (once) and returns it. */
export function normalizeScan(raw) {
    const galaxy = raw.galaxy;
    const schemas = raw.meta?.schemas;
    const names = schemas?.risk_vector_x1000;
    if (raw._normalized || !galaxy?.risks_flat || !names) return raw;
    raw._normalized = true;

    const width = names.length;
    const count = galaxy.names.length;
    const column = name => {
        const at = names.indexOf(name);
        return at < 0 ? null : Array.from({ length: count }, (_, i) => galaxy.risks_flat[i * width + at]);
    };
    const measured = name => new Set((column(name) || []).filter(v => v >= 0));

    // Metrics this scan did not really measure are left out instead of shown as a perfect score.
    const drop = new Set();
    // Spec tags are off by default in the engine, which then writes 0 for every file.
    if (![...measured('spec_match')].some(v => v > 0)) drop.add('spec_match');
    // Without usable git history the engine writes a neutral 50.0 for (nearly) every file, or one shared age.
    const ages = (column('stability') || []).filter(v => v >= 0);
    const noHistory = ages.filter(v => v === 500).length > ages.length * 0.9;
    if (noHistory || new Set(ages).size < 2) drop.add('stability');
    if (noHistory || (drop.has('stability') && measured('churn').size < 2)) drop.add('churn');

    const kept = names.map((name, at) => ({ name, at })).filter(m => !drop.has(m.name));
    const flat = new Array(count * kept.length);
    for (let i = 0; i < count; i++) {
        let functions = null;
        if (galaxy.satellite_offsets) {
            const [start, end] = functionRange(galaxy, i);
            functions = end - start;
        }
        kept.forEach(({ name, at }, k) => {
            let value = galaxy.risks_flat[i * width + at];
            // The engine stores time since the last change (100 = oldest). As an exposure, recently changed is high.
            if (name === 'stability' && value >= 0) value = 1000 - value;
            // Documentation is a share of functions: a file with none has nothing to document.
            if (name === 'documentation' && functions === 0) value = UNSCANNED;
            flat[i * kept.length + k] = value;
        });
    }
    galaxy.risks_flat = flat;
    schemas.risk_vector_x1000 = kept.map(m => m.name);
    if (schemas.satellites && galaxy.satellite_data_flat) schemas.satellites = schemas.satellites.slice(0, functionStride(raw));
    return raw;
}

/** The architecture group name of file i. */
export function architectureOf(raw, i) {
    const id = raw.galaxy.a_ids?.[i];
    return raw.meta?.schemas?.lookups?.archetypes?.[Array.isArray(id) ? id[0] : id] || 'Unclassified';
}
