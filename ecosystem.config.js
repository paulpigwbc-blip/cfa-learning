/**
 * PM2 Process Configuration for CFA Quiz Hub
 * 
 * Usage on server:
 *   pm2 start ecosystem.config.js
 *   pm2 save
 *   pm2 startup   (follow the printed instruction)
 */
module.exports = {
  apps: [
    {
      name: 'cfa-quiz-hub',
      script: './server.js',
      instances: 1,
      exec_mode: 'fork',
      env: {
        NODE_ENV: 'production',
        PORT: 8080,
      },
      error_file: './logs/error.log',
      out_file: './logs/output.log',
      log_date_format: 'YYYY-MM-DD HH:mm:ss',
      max_memory_restart: '512M',
    },
  ],
};
