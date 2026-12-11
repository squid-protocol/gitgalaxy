export const meta = {
  name: 'java-targets',
  description: 'Write, prove and measure hand-written Java-like targets for several equivalence cases in parallel, then re-prove each independently',
  whenToUse: 'Milestone Jobol to Java in 1 Easy Step (#47): the owner asks for more targets / proofs of what the Java should look like. args: [{case: "carddemo-coactupc", notes: "optional focus"}, ...]',
  phases: [
    { title: 'Build', detail: 'one agent per case: det port, target, proof, measure, README stage map, pushed branch' },
    { title: 'Re-prove', detail: 'an independent agent re-runs the proof and the score from the pushed branch' },
  ],
}

// Each item: {case, notes?}. Cases must have tests/equivalence/<case>/case.json and prove on the det port today.
const CASES = Array.isArray(args) ? args : []
if (!CASES.length) {
  log('No cases given: pass args as [{case: "<equivalence case>", notes: "..."}]')
  return []
}

const BUILT = {
  type: 'object',
  properties: {
    case: { type: 'string' },
    proved: { type: 'boolean' },
    scenarios: { type: 'string', description: 'e.g. "16/16", per case if several' },
    branch: { type: 'string' },
    commit: { type: 'string' },
    target_dir: { type: 'string' },
    proof_port_dir: { type: 'string', description: 'scratch copy of the port the proof ran on' },
    comparison: { type: 'string', description: 'markdown table target vs det port' },
    stage_map: { type: 'string', description: 'short list: piece -> stage -> exists / in flight / needs design / needs judgement' },
    surprises: { type: 'string' },
    blocker: { type: 'string', description: 'set when not proved' },
  },
  required: ['case', 'proved', 'branch'],
}

const CHECKED = {
  type: 'object',
  properties: {
    case: { type: 'string' },
    reproved: { type: 'boolean' },
    scenarios: { type: 'string' },
    numbers_match: { type: 'boolean', description: 'the README comparison matches java_likeness_score on the branch' },
    problems: { type: 'string' },
  },
  required: ['case', 'reproved', 'numbers_match'],
}

const results = await pipeline(
  CASES,
  (item) =>
    agent(
      `Build a hand-written Java-like target for equivalence case \`${item.case}\`, following the repo skill ` +
        '`.claude/skills/java-target/SKILL.md` exactly (worktree + branch `proto/target-<case>` from origin/main, ' +
        'det port in the P2 Java-like profile, target under tests/java_targets/<case>/, prove with ' +
        'tests/tools/equivalence.py, measure with tests/tools/java_likeness_score.py, README with the stage map, ' +
        'commit with the Co-Authored-By line from the session, push the branch, no PR). Use your own scratch dir ' +
        `under the scratch tree, named for the case. Never edit the case or the harness to pass. ` +
        (item.notes ? `Focus: ${item.notes}. ` : '') +
        'If it cannot be proved after real effort, return proved=false with the blocker.',
      { label: `build:${item.case}`, phase: 'Build', schema: BUILT },
    ),
  (built, item) =>
    built && built.proved
      ? agent(
          `Independently check a hand-written Java target. Case \`${item.case}\`, branch \`${built.branch}\` ` +
            `(commit ${built.commit || '?'}), target dir ${built.target_dir || 'tests/java_targets/' + item.case}. ` +
            'Fetch the branch into a fresh worktree of your own; make a fresh det port of the case ' +
            '(tests/tools/det_port.py run <case> --work <your scratch> --style structured --typed --groups --idiomatic); ' +
            "lay the target over a copy as the target's README says and run tests/tools/equivalence.py run <case> " +
            "--port <copy>; then run java_likeness_score.code_markers on the target's port/ and compare with the " +
            "README's comparison table. Do not change the target. Report what you saw, not what the README claims.",
          { label: `reprove:${item.case}`, phase: 'Re-prove', schema: CHECKED },
        ).then((checked) => ({ built, checked }))
      : { built, checked: null },
)

const rows = results.filter(Boolean)
const failed = rows.filter((r) => !r.built || !r.built.proved)
if (failed.length) log(`${failed.length} case(s) not proved: ${failed.map((r) => (r.built ? r.built.case : '?')).join(', ')}`)
return rows
