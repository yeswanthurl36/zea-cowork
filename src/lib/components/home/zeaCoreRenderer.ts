import * as THREE from 'three';

import {coreTint,type CoreFrame} from './zeaCoreState';
export type CoreRenderer = { resize:(w:number,h:number,ratio:number)=>void; draw:(frame:CoreFrame)=>void; dispose:()=>void };

function makePositions(count:number) {
	const values = new Float32Array(count*3);
	const phases = new Float32Array(count);
	for(let i=0;i<count;i++){
		const y=1-2*(i+.5)/count, r=Math.sqrt(1-y*y), theta=i*Math.PI*(3-Math.sqrt(5));
		const shell=.56+.44*Math.pow(Math.abs(Math.sin(i*1.782+1.3)),.4);
		values[i*3]=Math.cos(theta)*r*shell;values[i*3+1]=y*shell;values[i*3+2]=Math.sin(theta)*r*shell;
		phases[i]=(i*1.619)%6.283;
	}
	return {values,phases};
}
export function createCoreRenderer(canvas:HTMLCanvasElement, quality:boolean):CoreRenderer {
	// Refuse software WebGL when the browser reports a major performance caveat.
	// The caller keeps a separate Canvas2D surface, so context failure is harmless.
	const context=canvas.getContext('webgl2',{alpha:true,antialias:false,depth:true,powerPreference:quality?'high-performance':'low-power',failIfMajorPerformanceCaveat:true,premultipliedAlpha:true});
	if(!context)throw Error('Accelerated WebGL2 unavailable');
	const renderer=new THREE.WebGLRenderer({canvas,context,alpha:true,antialias:false});
	renderer.setClearColor(0x000000,0);
	const scene=new THREE.Scene();
	const camera=new THREE.PerspectiveCamera(34,1,.1,35);
	camera.position.set(0,0,4.95);
	const assembly=new THREE.Group();scene.add(assembly);
	const count=quality?3000:1750;
	const {values,phases}=makePositions(count);
	const pointGeo=new THREE.BufferGeometry();
	pointGeo.setAttribute('position',new THREE.BufferAttribute(values,3));
	pointGeo.setAttribute('phase',new THREE.BufferAttribute(phases,1));
	const uniforms={uTime:{value:0},uEnergy:{value:0},uTone:{value:new THREE.Color(1,.58,.19)},uRatio:{value:1},uFocus:{value:0},uSpread:{value:0},uSplit:{value:0}};
	const pointMat=new THREE.ShaderMaterial({
		uniforms,transparent:true,depthWrite:false,blending:THREE.AdditiveBlending,toneMapped:false,
		vertexShader:`
			attribute float phase; uniform float uTime; uniform float uEnergy; uniform float uRatio; uniform float uFocus; uniform float uSpread; uniform float uSplit;
			varying float vPulse; varying float vDepth;
			void main(){
				vec3 p=position*(1.0+0.025*sin(uTime*2.0+phase*3.0)+uEnergy*.065-uFocus*.12);
				float band=floor(clamp((position.y+1.0)*2.0,0.0,3.999))-1.5;
				p.y+=band*.36*uSplit;p.x+=sin(band*1.5)*.13*uSplit;
				vec4 mv=modelViewMatrix*vec4(p,1.0);
				vPulse=.48+.52*pow(.5+.5*sin(phase*5.0+uTime*(1.2+uEnergy*1.3)),4.0);
				vDepth=clamp(.62+(mv.z-modelViewMatrix[3].z)*.35,.28,1.0);
				gl_Position=projectionMatrix*mv;
				gl_PointSize=clamp((4.1+vPulse*5.0+uEnergy*2.4)*uRatio*(abs(modelViewMatrix[3].z)/max(1.0,-mv.z))*(1.0+uSpread*.85+uSplit*.22),2.0,28.0);
			}`,
		fragmentShader:`
			uniform vec3 uTone; uniform float uSpread; uniform float uSplit; varying float vPulse; varying float vDepth;
			void main(){float d=length(gl_PointCoord-.5)*2.0;if(d>1.0) discard;
			float halo=exp(-d*d*5.8)*(1.0-smoothstep(.65,1.0,d));
			float hot=exp(-d*d*31.0);vec3 col=mix(uTone,vec3(1.0,.93,.76),hot*.83);
			gl_FragColor=vec4(col,clamp((halo*(.38+.16*uSpread+.12*uSplit)+hot*.96)*vPulse*(.35+.65*vDepth),0.0,1.0));}`
	});
	const cloud=new THREE.Points(pointGeo,pointMat);assembly.add(cloud);
	// Connect a deterministic subset of particles. One GPU draw call for the entire network.
	const lines:number[]=[],crossLines:number[]=[];const band=(y:number)=>Math.floor(Math.max(0,Math.min(3.999,(y+1)*2)))-1.5;const n=quality?320:210;
	for(let i=0;i<n;i++)for(let j=i+1;j<n;j++){
		const a=Math.floor(i*count/n)*3,b=Math.floor(j*count/n)*3;
		const dx=values[a]-values[b],dy=values[a+1]-values[b+1],dz=values[a+2]-values[b+2];
		const d=dx*dx+dy*dy+dz*dz;if(d>.025&&d<.115){(band(values[a+1])===band(values[b+1])?lines:crossLines).push(values[a],values[a+1],values[a+2],values[b],values[b+1],values[b+2]);}
	}
	const lineGeo=new THREE.BufferGeometry();lineGeo.setAttribute('position',new THREE.Float32BufferAttribute(lines,3));
	const lineMat=new THREE.LineBasicMaterial({color:0xdb9b43,transparent:true,opacity:.17,depthWrite:false,blending:THREE.AdditiveBlending});
	const graph=new THREE.LineSegments(lineGeo,lineMat);assembly.add(graph);
	const crossGeo=new THREE.BufferGeometry();crossGeo.setAttribute('position',new THREE.Float32BufferAttribute(crossLines,3));const crossMat=lineMat.clone();const crossGraph=new THREE.LineSegments(crossGeo,crossMat);assembly.add(crossGraph);
	let previousSplit=-1;function splitLines(geometry:THREE.BufferGeometry,original:number[],split:number){const attr=geometry.getAttribute('position') as THREE.BufferAttribute;for(let i=0;i<original.length;i+=3){const b=band(original[i+1]);attr.setXYZ(i/3,original[i]+Math.sin(b*1.5)*.13*split,original[i+1]+b*.36*split,original[i+2]);}attr.needsUpdate=true;geometry.computeBoundingSphere();}
	const spokes:number[]=[];for(let i=0;i<22;i++){const a=i*2.399963,y=Math.sin(i*1.37)*.6;const r=Math.sqrt(1-y*y);spokes.push(Math.cos(a)*.24,Math.sin(a)*.24,0,Math.cos(a)*r*1.10,y*1.10,Math.sin(a)*r*1.10);}
	const spokeGeometry=new THREE.BufferGeometry();spokeGeometry.setAttribute('position',new THREE.Float32BufferAttribute(spokes,3));const spokeMaterial=new THREE.LineBasicMaterial({color:0xffb04a,transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending});const spokeField=new THREE.LineSegments(spokeGeometry,spokeMaterial);assembly.add(spokeField);
	const plates:THREE.Group[]=[];const plateMaterials:THREE.LineBasicMaterial[]=[];
	for(let bandIndex=0;bandIndex<4;bandIndex++){
		const y=-.75+bandIndex*.5,r=Math.sqrt(1-y*y)*.97,segments:number[]=[];
		for(let t=0;t<24;t++){const start=t*Math.PI/12,end=start+.19;for(let sub=0;sub<5;sub++){const a=start+(end-start)*sub/5,b=start+(end-start)*(sub+1)/5;segments.push(Math.cos(a)*r,0,Math.sin(a)*r,Math.cos(b)*r,0,Math.sin(b)*r);}}
		const geo=new THREE.BufferGeometry();geo.setAttribute('position',new THREE.Float32BufferAttribute(segments,3));const mat=new THREE.LineBasicMaterial({color:0xffbd6e,transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending});const plate=new THREE.Group();plate.add(new THREE.LineSegments(geo,mat));assembly.add(plate);plates.push(plate);plateMaterials.push(mat);
	}
	const rings:THREE.Group[]=[];
	const ringMats:THREE.LineBasicMaterial[]=[];
	for(let k=0;k<6;k++){
		const ring=new THREE.Group();ring.rotation.x=.6+k*.57;ring.rotation.y=.2+k*.72;
		const radius=1.03+k*.044;const positions:number[]=[];
		for(let seg=0;seg<12;seg++){
			const start=seg*Math.PI/6,span=.26+(seg%3)*.055;
			for(let step=0;step<14;step++){
				const a=start+span*step/14,b=start+span*(step+1)/14;
				positions.push(Math.cos(a)*radius,Math.sin(a)*radius,0,Math.cos(b)*radius,Math.sin(b)*radius,0);
			}
			const tick=start+span+.025;
			positions.push(Math.cos(tick)*radius,Math.sin(tick)*radius,0,Math.cos(tick)*(radius+.05),Math.sin(tick)*(radius+.05),0);
		}
		const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));
		const material=new THREE.LineBasicMaterial({color:k%3===0?0x66bfdc:0xffb24d,transparent:true,opacity:k%3===0?.38:.56,blending:THREE.AdditiveBlending,depthWrite:false});
		ring.add(new THREE.LineSegments(geometry,material));ringMats.push(material);
		// Twin offset arcs produce a luminous mechanical edge.
		const arc=new THREE.Mesh(new THREE.TorusGeometry(radius,.008,4,70,Math.PI*.47),new THREE.MeshBasicMaterial({color:k%3===0?0x9aeaff:0xffd38c,transparent:true,opacity:.8,blending:THREE.AdditiveBlending,depthWrite:false}));
		arc.rotation.z=k*1.2;ring.add(arc);rings.push(ring);assembly.add(ring);
	}
	// A compact shader-driven luminous plasma core (no full-screen raymarch/bloom pass).
	const plasmaUniforms={uTime:uniforms.uTime,uEnergy:uniforms.uEnergy,uTone:uniforms.uTone};
	const plasmaMat=new THREE.ShaderMaterial({uniforms:plasmaUniforms,transparent:true,depthWrite:false,blending:THREE.AdditiveBlending,toneMapped:false,
		vertexShader:`varying vec3 vP;varying vec3 vN;void main(){vP=position;vN=normalize(normalMatrix*normal);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
		fragmentShader:`uniform float uTime;uniform float uEnergy;uniform vec3 uTone;varying vec3 vP;varying vec3 vN;void main(){float rim=pow(1.0-abs(vN.z),2.3);float flow=sin(vP.x*24.+sin(vP.y*18.+uTime*1.6)*2.2+uTime*.9)+sin(vP.z*26.-uTime*1.3);float fil=pow(.5+.25*flow,3.);float a=.12+rim*.53+fil*.5;vec3 c=mix(uTone,vec3(1.,.96,.8),fil*.7);gl_FragColor=vec4(c,a*(.72+uEnergy*.17));}`
	});
	const plasma=new THREE.Mesh(new THREE.SphereGeometry(.24,32,24),plasmaMat);assembly.add(plasma);
	const inner=new THREE.Mesh(new THREE.TorusGeometry(.31,.015,6,60),new THREE.MeshBasicMaterial({color:0xffe2a5,transparent:true,opacity:.8,depthWrite:false,blending:THREE.AdditiveBlending}));inner.rotation.x=.8;assembly.add(inner);
	// Soft radial glow is a small transparent sprite, not an expensive post-processing target.
	const glowCanvas=document.createElement('canvas');glowCanvas.width=glowCanvas.height=64;
	const g=glowCanvas.getContext('2d')!;const gradient=g.createRadialGradient(32,32,0,32,32,32);gradient.addColorStop(0,'rgba(255,255,255,.7)');gradient.addColorStop(.2,'rgba(255,255,255,.28)');gradient.addColorStop(1,'rgba(255,255,255,0)');g.fillStyle=gradient;g.fillRect(0,0,64,64);
	const texture=new THREE.CanvasTexture(glowCanvas);const glowMat=new THREE.SpriteMaterial({map:texture,color:0xffae44,transparent:true,opacity:.7,depthWrite:false,blending:THREE.AdditiveBlending});const glow=new THREE.Sprite(glowMat);glow.scale.set(1.5,1.5,1);scene.add(glow);
	const targetColor=new THREE.Color();let currentEnergy=0,focus=0,disposed=false;
	return {
		resize(w,h,ratio){if(disposed)return;camera.aspect=w/h;camera.position.z=Math.max(4.95,4.95/camera.aspect);camera.updateProjectionMatrix();renderer.setPixelRatio(ratio);renderer.setSize(w,h,false);uniforms.uRatio.value=ratio;},
		draw({elapsed,angle,state,level,pointerX,pointerY,spread}){if(disposed||context.isContextLost())return;
			const split=Math.max(0,Math.min(1,spread-1));spread=Math.max(0,Math.min(1,spread));if(Math.abs(split-previousSplit)>.007){splitLines(lineGeo,lines,split);splitLines(crossGeo,crossLines,split);previousSplit=split;}
			const rgb=coreTint(state);targetColor.setRGB(...rgb);uniforms.uTone.value.lerp(targetColor,.16);
			const busy=state!=='ready'&&state!=='completed'&&state!=='error';const audio=Math.min(1,Math.max(0,level)*8);
			currentEnergy+=(Math.max(busy ? .38 : 0,audio)-currentEnergy)*.18;focus+=((state==='thinking' ? .8 : state==='searching' ? -.35 : 0)-focus)*.12;
			uniforms.uEnergy.value=currentEnergy;uniforms.uFocus.value=focus;uniforms.uTime.value=elapsed;uniforms.uSpread.value=spread;uniforms.uSplit.value=split;spokeMaterial.opacity=spread*.27;spokeMaterial.color.copy(uniforms.uTone.value);spokeField.scale.setScalar(1+.22*spread);spokeField.rotation.y=angle*.45;
			camera.position.z=Math.max(4.95,4.95/camera.aspect)*(1+.24*spread+.37*split);
			assembly.rotation.y=angle+pointerX*.16;assembly.rotation.x=.15+Math.sin(angle*.53)*.16+pointerY*.13;
			assembly.rotation.z=split*.20;
			cloud.scale.setScalar(1+.19*spread);graph.scale.copy(cloud.scale);crossGraph.scale.copy(cloud.scale);
			plates.forEach((plate,k)=>{plate.position.y=(-.75+k*.50+(k-1.5)*.36*split)*(1+.19*spread);plate.position.x=Math.sin((k-1.5)*1.5)*.13*split;plate.rotation.y=angle*(k%2?-.6:.75);plate.scale.setScalar(1+.19*spread);plateMaterials[k].opacity=split*.58;plateMaterials[k].color.copy(uniforms.uTone.value);});
			cloud.rotation.z=angle*.21;graph.rotation.z=cloud.rotation.z;lineMat.color.copy(uniforms.uTone.value);lineMat.opacity=.11+currentEnergy*.16;crossGraph.rotation.z=graph.rotation.z;crossMat.color.copy(lineMat.color);crossMat.opacity=(.11+currentEnergy*.16)*(1-.82*split);
			rings.forEach((ring,k)=>{ring.rotation.z=angle*(k%2?-.8:.65)+k;ring.rotation.x=.6+k*.57+spread*.46*Math.sin(k*1.9);ring.rotation.y=.2+k*.72+spread*.35*Math.cos(k*1.3);ring.scale.setScalar(1+spread*(.16+k*.045)+split*.10);ring.position.z=spread*(k-2.5)*.14+split*(k-2.5)*.30;ring.position.y=split*(k-2.5)*.26;ring.position.x=split*Math.sin(k*1.8)*.27;ringMats[k].opacity=(k%3===0?.30:.48)+currentEnergy*.15;if(k%3!==0)ringMats[k].color.copy(uniforms.uTone.value);});
			plasma.rotation.y=-angle*1.8;plasma.scale.setScalar(1+currentEnergy*.18);inner.rotation.y=angle*1.7;inner.scale.setScalar(1+.25*spread);glowMat.color.copy(uniforms.uTone.value);glow.scale.setScalar(1.60+currentEnergy*.60+.30*spread);
			renderer.render(scene,camera);
		},
		dispose(){if(disposed)return;disposed=true;scene.traverse(obj=>{const item=obj as THREE.Mesh;if(item.geometry)item.geometry.dispose();if(item.material){(Array.isArray(item.material)?item.material:[item.material]).forEach(m=>m.dispose());}});texture.dispose();renderer.dispose();renderer.forceContextLoss();}
	};
}
