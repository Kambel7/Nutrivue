// Values injected at build time by build.mjs (esbuild "define").
declare const process: {
  env: {
    API_URL?: string;
    APP_NAME?: string;
    NODE_ENV?: string;
  };
};

// CSS files are bundled by esbuild.
declare module "*.css";
