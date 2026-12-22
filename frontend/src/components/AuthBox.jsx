// Port of .auth-container / .authbox: centered white card in a 2fr-1fr-2fr grid.
export default function AuthBox({ children }) {
  return (
    <section className="grid grid-cols-[2fr_1fr_2fr] grid-rows-[2fr_1fr]">
      <div className="col-start-2 row-start-1 mt-[200px] w-full self-center justify-self-center rounded-[10px] border-20 border-white bg-white">
        {children}
      </div>
    </section>
  )
}
