import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import Heading from '../Heading'
import { recall } from '../myPage'
import OwnPageForm from '../choose/OwnPageForm'
import ReadyPages from '../choose/ReadyPages'

export default function Choose() {
  const { state, hash } = useLocation()
  const again: unknown = state?.again
  // After "Try again" the form is on top. Under the cards, it would jump away on a phone when they load.
  const [formFirst] = useState(hash === '#own')

  // Links from a stopped run point at one of the two halves.
  useEffect(() => {
    if (hash === '#ready' || hash === '#own') document.getElementById(hash.slice(1))?.focus()
  }, [hash])

  const cards = (
    <section key="ready" id="ready" tabIndex={-1} aria-labelledby="ready-title" className="min-w-0 outline-none focus-visible:shadow-none">
      <h2 id="ready-title" className="display-type text-[2.5rem]">
        Use a real textbook page
      </h2>
      <ReadyPages />
    </section>
  )
  const form = (
    <section key="own" id="own" tabIndex={-1} aria-labelledby="own-title" className="min-w-0 outline-none focus-visible:shadow-none">
      <h2 id="own-title" className="display-type text-[2.5rem]">
        Use your own page
      </h2>
      <OwnPageForm before={typeof again === 'string' ? recall(again) : null} />
    </section>
  )

  return (
    <>
      <Heading>Test a page</Heading>
      <div className="mt-12 grid gap-x-16 gap-y-16 lg:grid-cols-2">
        {formFirst ? [form, cards] : [cards, form]}
      </div>
    </>
  )
}
