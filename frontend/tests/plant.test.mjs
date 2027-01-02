// The planted mistakes, without a browser.
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { plant } from '../src/report/plant.ts'

const all = (text, count) => Array.from({ length: count }, (_, turn) => plant(text, turn).text)

describe('Plant a mistake', () => {
  it('changes one number, and nothing else', () => {
    const { text, says, parts } = plant('కుందేలు 7 నిమిషాలు ఆగింది.', 0)
    assert.equal(text, 'కుందేలు 11 నిమిషాలు ఆగింది.')
    assert.equal(says, 'We changed one number: 7 is now 11.')
    assert.deepEqual(parts.filter((part) => part.changed).map((part) => part.words), ['11'])
    assert.equal(parts.map((part) => part.words).join(''), text)
  })
  it('swaps two letters everywhere', () => {
    const { text, says } = plant('B से C तक, फिर C से नीचे', 0)
    assert.equal(text, 'C से B तक, फिर B से नीचे')
    assert.equal(says, 'We swapped two letters: every B is now C, and every C is now B.')
  })
  it('keeps the script of the digits and the decimals', () => {
    assert.equal(plant('१० मिनट', 0).text, '१५ मिनट')
    assert.equal(plant('౭ నిమిషాలు', 0).text, '౧౧ నిమిషాలు')
    assert.equal(plant('11.5', 0).text, '17.5')
    assert.equal(plant('0', 0).text, '2')
    assert.equal(plant('40కి', 0).text, '60కి')
  })
  it('leaves names, axes and units alone', () => {
    for (const text of ['t1, d12 d₁ m1.5', 'X அச்சு, Y அச்சு', 'A', 'ABC DE', ''])
      assert.equal(plant(text, 0), null, text)
    assert.deepEqual(all('5 V, 6 N', 2), ['5 V, 9 N', '8 V, 6 N'])
  })
  it('the next press plants another mistake, and then starts again', () => {
    const text = 'A 1, B 2, C 3'
    assert.equal(new Set([text, ...all(text, 5)]).size, 6)
    assert.deepEqual(plant(text, 5), plant(text, 0))
  })
})
