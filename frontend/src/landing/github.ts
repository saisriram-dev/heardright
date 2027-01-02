// Two real pull requests of this project, with the words of the GitHub check, copied on 2 January 2027.
// They are two different pull requests. Do not show them as one.
export const PULLS = [
  {
    passed: false,
    number: 1,
    title: 'Add the Telugu motion lesson, without descriptions',
    url: 'https://github.com/saisriram-dev/heardright/pull/1',
    check: 'HeardRight: not ready to go out',
    lines: [
      'clix-hare-tortoise, Telugu: 0, fail',
      'Figure b1 (distance-time graph), which has no description, broke 9 of 9 questions',
    ],
  },
  {
    passed: true,
    number: 2,
    title: 'Add the Telugu motion lesson with its approved description',
    url: 'https://github.com/saisriram-dev/heardright/pull/2',
    check: 'HeardRight: every lesson passed',
    lines: [
      'clix-hare-tortoise, Telugu: 100, pass',
      'clix-hare-tortoise-hi: a person has not approved these descriptions yet: b3, b5, b13',
    ],
  },
]
