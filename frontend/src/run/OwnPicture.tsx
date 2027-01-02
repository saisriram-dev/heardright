import type { MyPage } from '../myPage'

/** The backend sends no picture before the run is done, so this is the person's own file.
 *  While the Listener works it goes fully black: nobody has told us yet which words it can hear. */
export default function OwnPicture({ page, dark }: { page: MyPage | null; dark: boolean }) {
  return (
    <section aria-label="Your page" className="relative w-fit max-w-full border-2 border-ink">
      {page?.picture ? (
        <img src={page.picture} alt={`Your page: ${page.title}`} className="page-picture" />
      ) : (
        <div className="flex aspect-[5/7] w-[26rem] max-w-full flex-col justify-end p-6">
          <p className="display-type text-[3.25rem] break-words">{page ? page.file_name : 'Your page'}</p>
          {page?.page !== undefined && <p className="mt-4 text-2xl font-bold">Page {page.page}</p>}
          {!page && <p className="mt-4 text-xl">Its picture comes with the report.</p>}
        </div>
      )}
      <div data-dark={dark} className="page-dark" aria-hidden={!dark}>
        <p className="display-type text-[3.25rem]">The Listener can't see this page</p>
      </div>
    </section>
  )
}
