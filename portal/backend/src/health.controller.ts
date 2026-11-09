import { Controller, Get, Header, ServiceUnavailableException } from '@nestjs/common';
import { DatabaseService } from './database.service.js';

@Controller('api/health')
export class HealthController {
  constructor(private readonly database: DatabaseService) {}

  @Get('live')
  @Header('Cache-Control', 'no-store')
  live() {
    return { status: 'ok' };
  }

  @Get('ready')
  @Header('Cache-Control', 'no-store')
  async ready() {
    try {
      await this.database.checkConnection();
      return { status: 'ok', database: 'available' };
    } catch {
      throw new ServiceUnavailableException({
        status: 'unavailable', database: 'unavailable',
      });
    }
  }
}
