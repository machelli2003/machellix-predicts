const v = (name) => `rgb(var(--${name}) / <alpha-value>)`

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: { page: v('page'), panel: v('panel'), hover: v('hover'), line: v('line'), ink: v('ink'), muted: v('muted'), live: v('live'), navy: '#14284b', orange: '#f47a20' },
    },
  },
}
