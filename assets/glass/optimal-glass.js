/* Optimal · frosted glass (v1.6): reveal on scroll.
 * Adds .has-glass-js to <html>, then .is-in to each .reveal the first time it
 * scrolls into view, which plays the glass.css animations once. Without this
 * script nothing is hidden, so prerendered pages show the finished state.
 *
 *   <script src="assets/glass/optimal-glass.js" defer></script>
 *   OptimalGlass.replay(el)   plays a .reveal again (for tabs and steppers)
 */
(() => {
  if (typeof IntersectionObserver === 'undefined') return
  const root = document.documentElement
  root.classList.add('has-glass-js')
  const io = new IntersectionObserver(
    (entries) =>
      entries.forEach((e) => {
        if (!e.isIntersecting) return
        e.target.classList.add('is-in')
        io.unobserve(e.target)
      }),
    { threshold: 0.2 }
  )
  const watch = (scope = document) => scope.querySelectorAll('.reveal:not(.is-in)').forEach((el) => io.observe(el))
  const replay = (el) => {
    el.classList.remove('is-in')
    void el.offsetWidth
    el.classList.add('is-in')
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => watch())
  else watch()
  window.OptimalGlass = { watch, replay }
})()
