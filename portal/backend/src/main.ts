import 'reflect-metadata';
import { NestFactory } from '@nestjs/core';
import { NestExpressApplication } from '@nestjs/platform-express';
import { join } from 'node:path';
import type { IncomingMessage, ServerResponse } from 'node:http';
import { AppModule } from './app.module.js';

export async function createApplication() {
  const app = await NestFactory.create<NestExpressApplication>(AppModule);
  app.enableShutdownHooks();
  app.use((_request: IncomingMessage, response: ServerResponse, next: () => void) => {
    response.setHeader('X-Robots-Tag', 'noindex, nofollow');
    response.setHeader('X-Content-Type-Options', 'nosniff');
    response.setHeader('Referrer-Policy', 'no-referrer');
    next();
  });
  app.useStaticAssets(join(import.meta.dirname, '../../public'));
  return app;
}

if (import.meta.main) {
  void createApplication().then(app =>
    app.listen(Number(process.env.PORT ?? '3000'), '0.0.0.0'),
  ).catch(() => {
    // Configuration may contain secrets: do not print raw startup exceptions.
    process.stderr.write('Portal startup failed. Check database configuration and secret files.\n');
    process.exitCode = 1;
  });
}
