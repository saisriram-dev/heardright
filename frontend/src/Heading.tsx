/** The one big heading of a page. It also names the browser tab. */
export default function Heading({ children }: { children: string }) {
  return (
    <>
      <title>{children === 'HeardRight' ? children : `${children} | HeardRight`}</title>
      <h1 className="display-type text-[3.75rem]">{children}</h1>
    </>
  )
}
