import { readFileSync } from 'node:fs';
import { satteri } from '@astrojs/markdown-satteri';
import starlight from '@astrojs/starlight';
import { defineConfig } from 'astro/config';
import relativeLinks from './integrations/relative-links.mjs';
import { base, origin, tool, toolUrl } from './settings.mjs';

const documents = JSON.parse(readFileSync(new URL('./.data/docs.json', import.meta.url), 'utf8')); // written by `npm run data`

const slugOf = (name) => (name === 'index' ? 'docs' : `docs/${name}`);
const groups = [...new Set(documents.map((d) => d.group))];

export default defineConfig({
	site: origin,
	base,
	trailingSlash: 'always',
	prefetch: false,
	// Keeps the space between a word and the element on the next line.
	compressHTML: true,
	markdown: { processor: satteri({ features: { smartPunctuation: false } }) },
	devToolbar: { enabled: false },
	integrations: [
		starlight({
			title: 'mudskipper',
			description: 'mud is a build and package tool for C and C++. It fetches libraries, builds them with your compiler, and works in the CMake project you already have.',
			social: [{ icon: 'github', label: 'GitHub', href: toolUrl }],
			disable404Route: true, // src/pages/404.astro
			head: [
				{ tag: 'meta', attrs: { property: 'og:image', content: new URL(`${base.replace(/\/$/, '')}/social.png`, origin).href } },
				{ tag: 'meta', attrs: { property: 'og:image:alt', content: 'mudskipper: adding a C++ library shouldn’t be a project of its own. $ mud add fmt' } },
			],
			customCss: ['./src/styles/site.css'],
			components: {
				Header: './src/components/Header.astro',
				Hero: './src/components/Hero.astro',
				Footer: './src/components/Footer.astro',
			},
			markdown: { processedDirs: [`${tool}/docs`] },
			// Pages without a group stand on their own, after the groups.
			sidebar: groups.flatMap((group) => {
				const items = documents.filter((d) => d.group === group).map((d) => ({ label: d.title, slug: slugOf(d.slug) }));
				return group ? [{ label: group, items }] : items;
			}),
		}),
		relativeLinks(),
	],
});
