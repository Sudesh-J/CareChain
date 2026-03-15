#!/usr/bin/env node
/**
 * Environment setup helper script for frontend
 * Creates .env.local from .env.example if it doesn't exist
 */
const fs = require('fs');
const path = require('path');

function setupEnvFile() {
  const envExample = path.join(__dirname, '.env.example');
  const envLocal = path.join(__dirname, '.env.local');

  // Check if .env.local already exists
  if (fs.existsSync(envLocal)) {
    console.log('✓ .env.local file already exists');
    return;
  }

  // Check if .env.example exists
  if (!fs.existsSync(envExample)) {
    console.error('✗ .env.example not found');
    process.exit(1);
  }

  // Copy .env.example to .env.local
  try {
    const content = fs.readFileSync(envExample, 'utf8');
    fs.writeFileSync(envLocal, content);
    console.log('✓ Created .env.local file from .env.example');
    console.log('\n⚠ Remember to configure:');
    console.log('  - NEXT_PUBLIC_API_URL (if backend is not on localhost:8000)');
  } catch (error) {
    console.error('✗ Error creating .env.local:', error.message);
    process.exit(1);
  }
}

if (require.main === module) {
  console.log('AI Health Record System - Frontend Environment Setup\n');
  setupEnvFile();
}

module.exports = { setupEnvFile };
