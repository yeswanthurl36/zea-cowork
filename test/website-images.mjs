import assert from 'node:assert/strict';
import {findWebsiteImageSlots, websiteSlotId, replaceWebsiteImages, websiteAssetExtension} from '../src/lib/utils/websiteImages.ts';
const image = 'https://images.unsplash.com/photo-123?w=500';
const project = {
	files: {
		'app/page.tsx': `const products = [{ name: 'Wireless Earbuds', image: '${image}' }]; export default function Home(){return <a href="https://example.com">Home</a>}`,
		'app/cart/page.tsx': `const image = "${image}"; export default function Cart(){return <img src={image}/>;}`,
		'app/globals.css': '.hero { background-image: url(/images/banner.png); } @font-face { src:url(https://example.com/font.woff2); }'
	},
	routes: {'/':'app/page.tsx','/cart':'app/cart/page.tsx'}
};
const slots = findWebsiteImageSlots(project);
assert.equal(slots.length, 2);
assert.equal(slots[0].description, 'Wireless Earbuds');
assert.equal(slots[1].source, '/images/banner.png');
const hash = await websiteSlotId(image);
assert.match(hash, /^[a-f0-9]{64}$/);
const result = replaceWebsiteImages(project,new Map([[image,'/zea-assets/' + hash + '.png']]));
assert.ok(result.files['app/page.tsx'].includes('/zea-assets/' + hash));
assert.ok(result.files['app/cart/page.tsx'].includes('/zea-assets/' + hash));
assert.ok(project.files['app/page.tsx'].includes(image));
assert.equal(websiteAssetExtension('image/png'),'png');
assert.equal(websiteAssetExtension('image/svg+xml'),undefined);
console.log('Website image slot and export tests passed');
