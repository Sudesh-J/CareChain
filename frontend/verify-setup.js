#!/usr/bin/env node

/**
 * Setup Verification Script
 * Run this after installing dependencies to verify the Next.js + TypeScript + Tailwind setup
 */

const fs = require('fs');
const path = require('path');

const checks = [];

// Check 1: node_modules exists
checks.push({
  name: 'Dependencies installed',
  check: () => fs.existsSync(path.join(__dirname, 'node_modules')),
  fix: 'Run: npm install'
});

// Check 2: package.json has required dependencies
checks.push({
  name: 'Required dependencies in package.json',
  check: () => {
    const pkg = JSON.parse(fs.readFileSync(path.join(__dirname, 'package.json'), 'utf8'));
    const required = ['next', 'react', 'react-dom', 'typescript', 'tailwindcss'];
    return required.every(dep => 
      (pkg.dependencies && pkg.dependencies[dep]) || 
      (pkg.devDependencies && pkg.devDependencies[dep])
    );
  },
  fix: 'Check package.json for missing dependencies'
});

// Check 3: TypeScript config exists
checks.push({
  name: 'TypeScript configuration',
  check: () => fs.existsSync(path.join(__dirname, 'tsconfig.json')),
  fix: 'Create tsconfig.json'
});

// Check 4: Tailwind config exists
checks.push({
  name: 'Tailwind CSS configuration',
  check: () => fs.existsSync(path.join(__dirname, 'tailwind.config.ts')),
  fix: 'Create tailwind.config.ts'
});

// Check 5: PostCSS config exists
checks.push({
  name: 'PostCSS configuration',
  check: () => fs.existsSync(path.join(__dirname, 'postcss.config.js')),
  fix: 'Create postcss.config.js'
});

// Check 6: Next.js config exists
checks.push({
  name: 'Next.js configuration',
  check: () => fs.existsSync(path.join(__dirname, 'next.config.js')),
  fix: 'Create next.config.js'
});

// Check 7: Tailwind directives in globals.css
checks.push({
  name: 'Tailwind directives in globals.css',
  check: () => {
    const cssPath = path.join(__dirname, 'src', 'app', 'globals.css');
    if (!fs.existsSync(cssPath)) return false;
    const css = fs.readFileSync(cssPath, 'utf8');
    return css.includes('@tailwind base') && 
           css.includes('@tailwind components') && 
           css.includes('@tailwind utilities');
  },
  fix: 'Add Tailwind directives to src/app/globals.css'
});

// Check 8: Environment file exists
checks.push({
  name: 'Environment configuration',
  check: () => fs.existsSync(path.join(__dirname, '.env.local')) || 
                fs.existsSync(path.join(__dirname, '.env.example')),
  fix: 'Create .env.local from .env.example'
});

// Run all checks
console.log('\n🔍 Verifying Next.js + TypeScript + Tailwind CSS Setup\n');
console.log('='.repeat(60));

let allPassed = true;

checks.forEach((check, index) => {
  const passed = check.check();
  const icon = passed ? '✅' : '❌';
  console.log(`${icon} ${check.name}`);
  
  if (!passed) {
    console.log(`   → Fix: ${check.fix}`);
    allPassed = false;
  }
});

console.log('='.repeat(60));

if (allPassed) {
  console.log('\n✨ All checks passed! Your setup is complete.\n');
  console.log('Next steps:');
  console.log('  1. Run: npm run dev');
  console.log('  2. Open: http://localhost:3000');
  console.log('  3. Start building your application!\n');
  process.exit(0);
} else {
  console.log('\n⚠️  Some checks failed. Please fix the issues above.\n');
  process.exit(1);
}
