/*
 * Tailwind CSS build configuration.
 *
 * Compiled once at image build time (Dockerfile, stage "assets"), so the
 * Content-Security-Policy never has to allow a third-party script.
 *
 * Colours, radii and fonts are CSS variables defined in css/tokens.css. The
 * utilities below only expose them, so light and dark themes share one set of
 * class names. Components (buttons, rows, tables...) live in css/*.css;
 * utilities are for layout inside a page.
 */
const token = (name) => `var(--${name})`;

module.exports = {
    content: [
        '../templates/**/*.html',
        '../*/forms.py',      // repository layout
        '../forms/*.py',      // Docker build stage layout
        '../static/js/**/*.js',
    ],
    theme: {
        colors: {
            transparent: 'transparent',
            current: 'currentColor',
            canvas: token('canvas'),
            surface: token('surface'),
            sunken: token('sunken'),
            line: token('line'),
            ink: { DEFAULT: token('ink'), 2: token('ink-2'), 3: token('ink-3') },
            brand: token('brand'),
            ok: token('ok'),
            danger: token('danger'),
        },
        fontSize: {
            xs: ['0.75rem', '1.125rem'],
            sm: ['0.8125rem', '1.25rem'],
            base: ['0.875rem', '1.375rem'],
            md: ['1rem', '1.5rem'],
            lg: ['1.1875rem', '1.625rem'],
            xl: ['1.5rem', '1.875rem'],
        },
        extend: {},
    },
};
