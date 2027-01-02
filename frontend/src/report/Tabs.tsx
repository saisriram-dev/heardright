import { useRef, useState, type KeyboardEvent, type ReactNode, type Ref } from 'react'

export interface Tab<Id extends string> {
  id: Id
  name: string
  content: ReactNode
  /** true = once opened it stays on the page, only hidden, so nothing typed in it is lost */
  keep?: boolean
}

/** Arrow keys, Home and End move between tabs. Tab goes into the open one. */
export default function Tabs<Id extends string>({
  label,
  tabs,
  open,
  onOpen,
  ref,
}: {
  label: string
  tabs: Tab<Id>[]
  open: Id
  onOpen: (id: Id) => void
  ref?: Ref<HTMLDivElement>
}) {
  const [opened, setOpened] = useState<Id[]>([open])
  if (!opened.includes(open)) setOpened([...opened, open])
  const buttons = useRef<Partial<Record<Id, HTMLButtonElement | null>>>({})

  function onKeyDown(event: KeyboardEvent) {
    const now = tabs.findIndex((tab) => tab.id === open)
    const next = {
      ArrowRight: (now + 1) % tabs.length,
      ArrowLeft: (now - 1 + tabs.length) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    }[event.key]
    if (next === undefined) return
    event.preventDefault()
    onOpen(tabs[next].id)
    buttons.current[tabs[next].id]?.focus()
  }

  return (
    <div ref={ref} className="scroll-mt-28">
      <div role="tablist" aria-label={label} onKeyDown={onKeyDown} className="flex border-b-4 border-ink">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            ref={(button) => {
              buttons.current[tab.id] = button
            }}
            type="button"
            role="tab"
            id={`tab-${tab.id}`}
            aria-selected={open === tab.id}
            aria-controls={open === tab.id ? `panel-${tab.id}` : undefined}
            tabIndex={open === tab.id ? 0 : -1}
            onClick={() => onOpen(tab.id)}
            className={`display-type flex-auto px-2 pt-4 pb-3 text-2xl/[0.85] transition-colors duration-200 sm:flex-none sm:px-6 sm:text-4xl/[0.85] ${
              open === tab.id ? 'bg-ink text-paper' : 'hover:underline'
            }`}
          >
            {tab.name}
          </button>
        ))}
      </div>
      {tabs
        .filter((tab) => tab.id === open || (tab.keep && opened.includes(tab.id)))
        .map((tab) => (
          <div key={tab.id} role="tabpanel" id={`panel-${tab.id}`} aria-labelledby={`tab-${tab.id}`} tabIndex={0} hidden={tab.id !== open} className="pt-8">
            {tab.content}
          </div>
        ))}
    </div>
  )
}
