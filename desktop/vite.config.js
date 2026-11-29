import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
const target=process.env.KIAM_BACKEND_ORIGIN||'http://127.0.0.1:8769';
export default defineConfig({plugins:[react()],server:{host:'127.0.0.1',port:5174,strictPort:true,proxy:{
  '/api':{target,changeOrigin:true},
  '/score-engine':{target,changeOrigin:true,rewrite:path=>path.replace(/^\/score-engine/,'')||'/'},
}}});
