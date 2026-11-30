/* Shared RGB lookup tables for WebGL and Canvas. */
globalThis.RFPalettes=Object.freeze({
 'classic':['#000018','#002780','#00a8d0','#00ef90','#ffff00','#ff4700','#ffffff'],
 'viridis':['#440154','#3b528b','#21918c','#5ec962','#fde725'],
 'inferno':['#000004','#420a68','#932667','#dd513a','#fca50a','#fcffa4'],
 'magma':['#000004','#3b0f70','#8c2981','#de4968','#fe9f6d','#fcfdbf'],
 'plasma':['#0d0887','#7e03a8','#cc4778','#f89540','#f0f921'],
 'ice':['#030b16','#123e70','#168fc2','#76e5ff','#ffffff'],
 'thermal':['#000000','#750000','#e54500','#ffcf00','#ffffff'],
 'grayscale':['#000000','#ffffff'],
 'green':['#000000','#004820','#00b34f','#aaffb8'],
 'amber':['#000000','#643700','#ed9a00','#fff2bf'],
 'turbo':['#30123b','#4662d7','#28bbeb','#32f298','#a4fc3b','#f9ba38','#e4470a','#7a0403'],
 'blue-orange':['#07152e','#1664ad','#c8e2f5','#f9be78','#b83a08'],
 'purple-cyan':['#100522','#47147a','#9b3ac2','#00b8d9','#c9ffff'],
 'high-contrast':['#000000','#132970','#00ffff','#ffff00','#ffffff']
});
globalThis.rfRGB=s=>[1,3,5].map(i=>parseInt(s.slice(i,i+2),16));
globalThis.rfLUT=name=>{let stops=(RFPalettes[name]||RFPalettes.classic).map(rfRGB),lut=new Uint8Array(256*4);for(let i=0;i<256;i++){let x=i/255*(stops.length-1),a=Math.min(stops.length-2,Math.floor(x)),t=x-a;for(let c=0;c<3;c++)lut[4*i+c]=Math.round(stops[a][c]*(1-t)+stops[a+1][c]*t);lut[4*i+3]=255;}return lut;};
