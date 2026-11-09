import { Injectable, Logger, OnApplicationShutdown } from '@nestjs/common';
import { readFileSync } from 'node:fs';
import { Pool } from 'pg';

@Injectable()
export class DatabaseService implements OnApplicationShutdown {
  private readonly logger = new Logger(DatabaseService.name);
  private readonly pool: Pool;

  constructor() {
    const passwordFile = process.env.DB_PASSWORD_FILE;
    if (!passwordFile) throw new Error('DB_PASSWORD_FILE must be configured');
    const password = readFileSync(passwordFile, 'utf8').trim();
    if (!password) throw new Error('Database password file is empty');
    this.pool = new Pool({
      host: process.env.DB_HOST ?? 'db',
      port: Number(process.env.DB_PORT ?? '5432'),
      database: process.env.DB_NAME ?? 'b2b_portal',
      user: process.env.DB_USER ?? 'portal_app',
      password,
      max: 5,
      connectionTimeoutMillis: 2000,
      query_timeout: 2000,
      statement_timeout: 2000,
      idleTimeoutMillis: 10000,
    });
    // Idle connections can fail when PostgreSQL restarts. Keep the server alive;
    // readiness checks use fresh connections from the pool after recovery.
    this.pool.on('error', () => this.logger.warn('Database connection lost'));
  }

  async checkConnection(): Promise<void> {
    await this.pool.query('SELECT 1');
  }

  async onApplicationShutdown(): Promise<void> {
    await this.pool.end();
  }
}
