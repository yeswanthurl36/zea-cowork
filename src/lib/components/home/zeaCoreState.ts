export type CoreState = 'ready' | 'working' | 'loading' | 'voice' | 'listening' | 'speaking' | 'thinking' | 'generating' | 'creating' | 'searching' | 'completed' | 'error';
export type GraphicsMode = 'auto' | 'quality' | 'cpu';
export type HologramModule = {label:string;value:string|number;detail?:string;actionLabel?:string;action?:()=>void};
export type CoreFrame = {elapsed:number;angle:number;state:CoreState;level:number;pointerX:number;pointerY:number;spread:number};
export const statePalette:Record<CoreState,[number,number,number]>={
	ready:[1,.58,.19],working:[1,.68,.25],loading:[.30,.75,1],voice:[.25,.88,1],
	listening:[.23,.77,1],speaking:[.22,1,.76],thinking:[.64,.72,1],generating:[1,.73,.32],
	creating:[.52,.94,1],searching:[.32,.85,1],completed:[.28,1,.65],error:[1,.28,.19]
};
export const stateSpeed=(state:CoreState)=>(typeof document!=='undefined'&&document.documentElement.dataset.zeaIntensity==='subtle' ? .45 : 1)*((state==='ready'||state==='completed'||state==='error') ? .19 : state==='listening' ? .32 : state==='thinking' ? .52 : .72);
export function graphicsPreference(value:unknown):GraphicsMode{return value==='cpu'||value==='quality'?value:'auto';}

export const coreStateLabel:Record<CoreState,string>={ready:'Standing by',working:'Processing request',loading:'Connecting',voice:'Voice session',listening:'Listening',speaking:'Speaking',thinking:'Thinking',generating:'Receiving response',creating:'Creating artifact',searching:'Searching sources',completed:'Response complete',error:'Request failed'};
export function conversationCoreState(message:any,busy:boolean,bridge:any):CoreState{
	if(bridge?.error)return 'error';
	if(bridge?.connecting)return 'loading';
	if(bridge?.connected){if(bridge.speaking)return 'speaking';if(bridge.working)return 'thinking';return bridge.muted?'ready':'listening';}
	if(message?.role==='assistant'&&message.error)return 'error';
	if(busy){
		const recent=message?.statusHistory?.at(-1)??message?.status;
		if(recent&&!recent.done){const action=String(recent.action??'');if(action==='image_generation'||action==='video_generation'||action==='code_interpreter')return 'creating';if(action==='web_search'||action==='knowledge_search'||action==='search')return 'searching';}
		return message?.role==='assistant'&&(message.content||message.output?.length)?'generating':'thinking';
	}
	return message?.role==='assistant'&&message.done?'completed':'ready';
}

/** Keep semantic error/success states distinct while theming the core's neutral glow. */
export function coreTint(state:CoreState):[number,number,number]{
 const rgb=statePalette[state]??statePalette.ready;
 const theme=typeof document==='undefined'?'amber':document.documentElement.dataset.zeaTheme;
 if(state==='error'||state==='completed')return rgb;
 if(theme==='kali')return [.21,.48,.94];
 if(theme==='macos')return [.04,.52,1];
 return rgb;
}