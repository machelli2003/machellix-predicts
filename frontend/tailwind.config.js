const v = (name) => `rgb(var(--${name}) / <alpha-value>)`

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: { ground: v('ground'), raised: v('raised'), line: v('line'), ink: v('ink'), muted: v('muted'), accent: v('accent'), navy: '#14284B', orange: '#F47A20', cream: '#FDF7EC' },
      fontFamily: { sans: ["'Archivo Variable'", 'Arial', 'sans-serif'] },
    },
  },
}
