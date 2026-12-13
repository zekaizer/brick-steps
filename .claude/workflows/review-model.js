export const meta = {
  name: 'review-model',
  description: 'Review a model the way a builder meets it: build order, forces, manual, docs; each finding is checked by a second agent',
  whenToUse: 'Before asking the maintainer to publish a model whose structure, build order or mechanism changed. args: {slug, base?, facts?, photos?, lenses?}',
  phases: [{ title: 'Review' }, { title: 'Verify' }],
}

// args.slug: the model. args.base: what to compare with (default main). args.facts: what real builds showed, in plain
// text. args.photos: absolute paths of the maintainer's photos. args.lenses: some of the names below (default all).
const { slug, base = 'main', facts = '', photos = [], lenses } = args || {}
if (!slug) throw new Error('args.slug is missing')

const CONTEXT = `Review models/${slug} in this repository at HEAD; git diff ${base}...HEAD shows the change.
READ ONLY: edit no tracked file, switch no branch. Scratch files go under .verify/review-${slug}/ in a folder of your own.
Load the skills ldraw-spike and verify-model first. Axes: +X right, -Y up, -Z front; 20 LDU is one hole, 8 mm.
lc check exits 0, so look for what it cannot see. Report only a defect you reproduced or measured, with the numbers, and say whether ${base} has it too.
${facts ? `What real builds showed: ${facts}` : 'spec.md says what real builds showed.'}
${photos.length ? `The maintainer's photos, look at them: ${photos.join(' ')}` : ''}
Write in Korean.`

const LENSES = {
  build: `Can a child build it in the order of the steps? Walk every step the change touches and every later step whose way it could close. For each part: a free straight way in from the side it really comes from (an axle with a stop only from its stop's side), room for its whole length there, something that holds it, and nothing that falls or is pulled off before the model is finished. Measure with scripts/ldraw_measure.py sweep, not with boxes.`,
  forces: `Does the mechanism work? Follow each load from where it acts to the frame, the pull of a rubber band and of a track included. At each part on the way say what stops it: a face it rests on, or only the grip of a bush, an axle hole or a pin along the pull. Grip along a pull is a defect: a bush did not hold tank 5's guide axle. Check that a face that stops an axle has material there and not a hole. Move every moving group through its whole travel and past it (sweep, gap): what stops it at each end, also while a track or a band is not on yet?`,
  manual: `Look at the manual as a child sees it: build it with the verify-brick-steps skill (a RUN_ID of your own, stop it afterwards) and take a contact sheet of every changed step with the steps journey of drive.mjs. Are the new parts visible in the picture and in the 3D view, does a part float or move through another, is the tray right, is a sub-assembly's name clear, can left be told from right, does the picture match the photos?`,
  docs: `Is every changed statement true? spec.md, the reasons in findings.yaml, comments in model.mpd (also those that describe what is gone), the revision note, CHANGELOG, design-lessons, skills. Measure each number the text quotes. Where the drawing departs from the maintainer's build, the text must say so.`,
}

const FINDINGS = {
  type: 'object', required: ['findings', 'checked'],
  properties: {
    checked: { type: 'string', description: 'what was looked at and found right, and what was not looked at' },
    findings: {
      type: 'array',
      items: {
        type: 'object', required: ['title', 'where', 'evidence', 'severity', 'fix'],
        properties: {
          title: { type: 'string' }, where: { type: 'string' }, evidence: { type: 'string' },
          severity: { type: 'string', enum: ['high', 'medium', 'low'] }, fix: { type: 'string' },
        },
      },
    },
  },
}
const VERDICTS = {
  type: 'object', required: ['verdicts'],
  properties: {
    verdicts: {
      type: 'array',
      items: {
        type: 'object', required: ['title', 'real', 'why'],
        properties: { title: { type: 'string' }, real: { type: 'boolean' }, why: { type: 'string' } },
      },
    },
  },
}

const names = lenses || Object.keys(LENSES)
const unknown = names.filter((n) => !LENSES[n])
if (unknown.length) throw new Error(`no such lens: ${unknown.join(', ')}`)

return await pipeline(
  names,
  (name) => agent(`${CONTEXT}\n\n${LENSES[name]}`, { label: `review:${name}`, phase: 'Review', schema: FINDINGS }),
  async (review, name) => {
    if (!review) return { lens: name, failed: true }
    if (!review.findings.length) return { lens: name, ...review }
    const checked = await agent(
      `${CONTEXT}\n\nAnother reviewer reported the findings below. Try to refute each by measuring it yourself, with your own commands. real is false when it does not reproduce. Say when two findings must be fixed together.\n${JSON.stringify(review.findings)}`,
      { label: `verify:${name}`, phase: 'Verify', schema: VERDICTS })
    return { lens: name, ...review, verdicts: checked ? checked.verdicts : 'not verified' }
  },
)
